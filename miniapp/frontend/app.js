const telegram = window.Telegram?.WebApp;
const status = document.querySelector('#status');
// Account for the persistent shell when a browser or virtual keyboard scrolls
// an editor into view. Geometry comes from the current visual viewport.
function keepUserEditorVisible() {
  const editor = document.activeElement;
  if (!editor?.matches?.('textarea, input:not([type="hidden"]), select')) return;
  const viewport = window.visualViewport;
  const viewportTop = viewport?.offsetTop || 0;
  const viewportBottom = viewportTop + (viewport?.height || window.innerHeight);
  const header = document.querySelector('.fb-header')?.getBoundingClientRect();
  const footer = document.querySelector('.fb-bottom-nav')?.getBoundingClientRect();
  const top = Math.max(viewportTop, header?.bottom || 0) + 12;
  const bottom = Math.min(viewportBottom, footer?.top ?? viewportBottom) - 12;
  const rect = editor.getBoundingClientRect();
  if (rect.height > bottom - top) window.scrollBy(0, rect.top - top);
  else if (rect.bottom > bottom) window.scrollBy(0, rect.bottom - bottom);
  else if (rect.top < top) window.scrollBy(0, rect.top - top);
}
const scheduleEditorVisibility = () => window.requestAnimationFrame(keepUserEditorVisible);
document.addEventListener?.('focusin', scheduleEditorVisibility);
window.addEventListener?.('resize', scheduleEditorVisibility);
window.visualViewport?.addEventListener?.('resize', scheduleEditorVisibility);
// Keep the successful connection announcement available to assistive technology
// while giving the workspace back to the user. Any subsequent message is visible.
if (status && typeof MutationObserver !== 'undefined') {
  const syncConnectionNotice = () => {
    if (status.textContent === 'Подключено') status.dataset.quiet = 'true';
    else delete status.dataset.quiet;
  };
  new MutationObserver(syncConnectionNotice).observe(status, { childList: true, characterData: true, subtree: true });
  syncConnectionNotice();
}
const themeStatus = document.querySelector('#theme-status');
const retryTheme = document.querySelector('#retry-theme');
const themeInputs = [...document.querySelectorAll('[name=theme]')];
let wantedTheme;
const works = document.querySelector('#works');
let token;
let page = 0;
let worksRevision = 0;
let previewRevision = 0;
let openPreview;
let referralLoaded = false;
let referralRequest;
let activePanel = 'home';
let accessRevision = 0;
let accessFailure;
let userLaunch;
let userSignedOut = false;
let logoutPending = false;
let r106Revision = 0;
let r106Kind;
let r106Pages = [];
let r106Index = 0;
let r106Work;
let r106Draft;
let r106Quote;
let r106ListScroll = 0;
const r106URLs = new Set();
const logoutButton = document.querySelector('#user-logout');
const logoutMessage = 'Вы вышли. Закройте окно и откройте «Приложение» кнопкой в боте Telegram.';
logoutButton.onclick = async () => {
  if (!token || accessFailure || logoutPending) return;
  logoutPending = true;
  logoutButton.disabled = true;
  status.textContent = 'Выполняется выход…';
  try {
    const response = await request('/api/v1/session', {method:'DELETE'});
    if (response.status !== 204) throw Error('Неожиданный ответ сервера.');
    // UI-only marker for this consumed launch; never a credential or new proof.
    sessionStorage.setItem('miniapp.user.logout', userLaunch);
    userSignedOut = true;
    clearAccess(Error(logoutMessage));
    status.dataset.error = 'false';
  } catch (error) {
    showError(Error('Выход не подтверждён сервером. ' + error.message));
  } finally {
    logoutPending = false;
    logoutButton.disabled = !token;
  }
};

async function request(path, options = {}) {
  if (accessFailure) throw accessFailure;
  const revision = accessRevision;
  const current = () => { if (revision !== accessRevision) throw accessFailure; };
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers: { ...(options.headers ?? {}), ...(token ? { Authorization: 'Bearer ' + token } : {}) },
    });
  } catch (error) {
    if (!(error instanceof TypeError)) throw error;
    throw Object.assign(Error('Нет связи с сервером. Проверьте подключение.'), {networkError: true});
  }
  // A confirmed logout receipt remains valid after a concurrent denial.
  if (path === '/api/v1/session' && options.method === 'DELETE' && response.status === 204) return response;
  current();
  if (response.status === 401 || response.status === 403) {
    let body, plainCode;
    try { body = await response.clone().json(); } catch { plainCode = (await response.clone().text()).trim(); }
    current();
    const code = body?.error?.code ?? body?.code ?? plainCode;
    const operationDenied = response.status === 403 && ['REPORT_BANNED', 'PROTECTED_OWNER'].includes(code);
    const accountDenied = ['AUTH_REQUIRED', 'SESSION_EXPIRED', 'ADMISSION_DENIED', 'ADMISSION_REVOKED', 'CONSENT_REQUIRED'].includes(code);
    const adminDenied = response.status === 403 && path.startsWith('/api/v1/admin/') && !accountDenied;
    const error = Object.assign(Error(response.status === 401
      ? 'Откройте приложение заново из Telegram.'
      : operationDenied ? 'Операция недоступна. Доступ к аккаунту сохранён.'
      : adminDenied ? 'Административный раздел недоступен.'
      : 'Откройте бот и проверьте доступ к аккаунту.'), {status: response.status, code});
    if (!operationDenied && !adminDenied) clearAccess(error);
    else if (adminDenied) {
      adminRequest++;
      document.querySelector('#admin-report').replaceChildren();
      document.querySelector('#admin-status').textContent = error.message;
    }
    throw error;
  }
  if (response.status === 428 || (response.status===409 && ['/api/v1/session','/api/v1/consents'].includes(path))) {
    let documents;
    if (path === '/api/v1/session' && response.status===428) documents = await response.json();
    else {
      const currentDocuments = await fetch('/api/v1/legal');
      if (!currentDocuments.ok) throw Error('Актуальные документы недоступны. Повторите позже.');
      const data = await currentDocuments.json(); documents = data.data ?? data;
    }
    offerConsent(documents);
    throw Object.assign(Error('Прочитайте документы и подтвердите согласие.'), {documents});
  }
  if (!response.ok) throw Object.assign(Error('Не удалось получить данные.'), { status: response.status });
  // A denial from another concurrent request also invalidates bodies already
  // received but not yet decoded, so they cannot restore cached private data.
  for (const method of ['json', 'blob']) {
    const read = response[method].bind(response);
    response[method] = async () => { const value = await read(); current(); return value; };
  }
  return response;
}

function clearAccess(error) {
  accessFailure = error;
  accessRevision++;
  token = undefined;
  clearR106Library();
  window.R122SupportUser?.reset?.();
  window.R124UserSections?.reset?.();
  logoutButton.hidden = true;
  sessionStorage.removeItem('miniapp.user.session');
  worksRevision++; balanceRevision++; cardRevision++; ownerSupportRevision++; adminRequest++;
  referralFinanceRequest++;
  closePreview();
  window.R117StudiosUser?.reset?.();
  window.R118ReferralsUser?.reset?.();
  referralLoaded = false;
  referralRequest = null;
  pendingSupport = null;
  catalogueEntries = [];
  history.replaceState({...history.state, jobId: null}, '');
  for (const id of ['works', 'jobs', 'models', 'profile-documents', 'admin-report', 'stars-history',
    'owner-support-list', 'owner-support-history', 'referral-finances-history']) {
    document.getElementById(id).replaceChildren();
  }
  resetR119Topup();
  for (const id of ['referral-code', 'referral-link', 'referrer-status', 'referral-copy-status',
    'referral-finances-summary', 'job-id', 'job-status', 'invoice-notice']) document.getElementById(id).textContent = '';
  document.querySelector('#owner-support-text').value = '';
  document.querySelector('#profile-status').textContent = '';
  document.querySelector('#admin-status').textContent = '';
  document.querySelector('#available').textContent = document.querySelector('#reserved').textContent = '—';
  const headerBalance = document.getElementById('fb-header-balance');
  if (headerBalance) headerBalance.textContent = '—';
  const supportBadge = document.getElementById('fb-support-badge');
  if (supportBadge) { supportBadge.hidden = true; supportBadge.textContent = ''; }
  document.querySelector('#job-card').hidden = true;
  document.querySelector('#library-overview').hidden = false;
  for (const id of ['buy-stars', 'stars-pack', 'job-result', 'cancel-job', 'retry-startup']) document.getElementById(id).hidden = true;
  document.querySelector('#job-result').onclick = null;
  document.querySelectorAll('main button:not([data-panel]):not([data-nav-panel]):not(.fb-back-btn), main input, main select, main textarea')
    .forEach(control => { control.disabled = true; });
  showError(error);
}

function listItem(text) {
  const item = document.createElement('li');
  item.textContent = text;
  return item;
}

const buyStars = document.querySelector('#buy-stars');
const invoiceNotice = document.querySelector('#invoice-notice');
const paymentStates = {pending: 'Ожидает оплаты', succeeded: 'Оплачен', refunding: 'Возврат в обработке',
  refunded: 'Возвращён', review: 'На проверке'};
let paymentPage = 0;
let balanceRevision = 0;

const r119TopupStates = {
  new: 'Готов к оплате', creating: 'Создание платежа', unknown: 'Проверяем исход создания',
  pending: 'Ожидает оплаты', paid: 'Оплачено', partially_refunded: 'Частичный возврат',
  cancelled: 'Отменён', expired: 'Срок оплаты истёк', error: 'Ошибка',
  review: 'Требуется сверка', refunded: 'Возвращён',
};
const r119AccountDeniedCodes = new Set(['AUTH_REQUIRED', 'SESSION_EXPIRED', 'ADMISSION_DENIED', 'ADMISSION_REVOKED', 'CONSENT_REQUIRED']);
let r119GatewaysData = null;
let r119SelectedGatewayId = null;
let r119TopupOrder = null;
let r119TopupPending = false;
let r119TopupOp = null;
let r119TopupStatusText = '';
let r119TopupStatusError = false;
let r119CustomDraftValue = '';

function resetR119Topup() {
  r119GatewaysData = null;
  r119SelectedGatewayId = null;
  r119TopupOrder = null;
  r119TopupPending = false;
  r119TopupOp = null;
  r119TopupStatusText = '';
  r119TopupStatusError = false;
  r119CustomDraftValue = '';
  const box = document.getElementById('r119-topup-box');
  if (box) {
    box.replaceChildren();
    box.hidden = true;
  }
}

function r119FormatMinor(minor, currency) {
  const raw = String(minor ?? '').trim();
  const cur = String(currency || '').toUpperCase();
  if (!/^\d+$/.test(raw)) return `${raw || 'н/д'}${cur ? ' ' + cur : ''}`;
  if (cur === 'XTR') return `${raw} XTR`;
  const padded = raw.padStart(3, '0');
  const whole = padded.slice(0, -2);
  const frac = padded.slice(-2);
  const formatted = frac === '00' ? whole : `${whole}.${frac}`;
  return cur === 'RUB' ? `${formatted} ₽` : `${formatted}${cur ? ' ' + cur : ''}`;
}

function r119ParseCustomMinor(text, currency) {
  const trimmed = String(text ?? '').trim();
  const cur = String(currency || '').toUpperCase();
  if (cur === 'XTR') {
    if (!/^[1-9]\d{0,9}$/.test(trimmed)) return null;
    const val = Number(trimmed);
    return Number.isSafeInteger(val) && val > 0 ? val : null;
  }
  const m = trimmed.match(/^(\d{1,8})(?:[.,](\d{1,2}))?$/);
  if (!m) return null;
  const minorStr = (m[1] + (m[2] ?? '').padEnd(2, '0')).replace(/^0+/, '') || '0';
  const val = Number(minorStr);
  return Number.isSafeInteger(val) && val > 0 ? val : null;
}

async function r119TopupRequest(path, options = {}) {
  if (accessFailure) throw accessFailure;
  const revision = accessRevision;
  const current = () => { if (revision !== accessRevision) throw accessFailure; };
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers: {
        'X-Contract-Version': 'r1',
        'X-Request-ID': (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') ? crypto.randomUUID() : String(Date.now()),
        ...(options.headers ?? {}),
        ...(token ? { Authorization: 'Bearer ' + token } : {}),
      },
    });
  } catch (error) {
    if (!(error instanceof TypeError)) throw error;
    throw Object.assign(Error('Нет связи с сервером. Проверьте подключение.'), { networkError: true });
  }
  current();
  let body = null;
  const raw = await response.text();
  current();
  if (raw) {
    try { body = JSON.parse(raw); } catch { body = null; }
  }
  if (response.status === 428) {
    let docs = body?.data ?? body;
    if (!docs?.documents) {
      const res = await fetch('/api/v1/legal');
      if (!res.ok) throw Error('Актуальные документы недоступны. Повторите позже.');
      const val = await res.json();
      docs = val.data ?? val;
    }
    offerConsent(docs);
    throw Object.assign(Error('Прочитайте документы и подтвердите согласие.'), { status: 428, documents: docs });
  }
  const code = body?.error?.code ?? body?.code ?? (raw && /^[A-Z0-9_]+$/.test(raw.trim()) ? raw.trim() : undefined);
  if (response.status === 401 || (response.status === 403 && r119AccountDeniedCodes.has(code))) {
    const err = Object.assign(Error(response.status === 401
      ? 'Откройте приложение заново из Telegram.'
      : 'Откройте бот и проверьте доступ к аккаунту.'), { status: response.status, code });
    clearAccess(err);
    throw err;
  }
  if (!response.ok) {
    const serverMsg = body?.error?.message ?? body?.message;
    const msg = serverMsg || (response.status === 403 ? 'Операция недоступна для текущего шлюза или суммы.'
      : response.status === 409 ? 'Параметры пополнения изменились. Обновите баланс.'
      : response.status === 422 ? 'Проверьте выбранную сумму или валюту.'
      : 'Не удалось выполнить операцию пополнения.');
    throw Object.assign(Error(msg), { status: response.status, code });
  }
  return body?.data ?? body;
}

async function fetchR119PaymentGateways() {
  try {
    return await r119TopupRequest('/api/v1/payment-gateways');
  } catch (error) {
    if (error?.status === 404) return null;
    if (accessFailure) throw error;
    return { _error: error?.message || 'Пополнение временно недоступно.' };
  }
}

function r119TopupTargetHost(panel = activePanel) {
  if (panel === 'account') {
    const accountSlot = document.getElementById('fb-account-topup-slot');
    if (accountSlot) return accountSlot;
  }
  const balanceHost = document.getElementById('fb-balance-topup-host');
  if (balanceHost) return balanceHost;
  return document.querySelector('#balance');
}

function mountR119TopupBox(panel = activePanel) {
  const box = document.getElementById('r119-topup-box');
  if (!box) return;
  const target = r119TopupTargetHost(panel);
  if (target && box.parentNode !== target && typeof target.append === 'function') {
    target.append(box);
  }
}

async function ensureR119TopupForAccount() {
  if (!token || accessFailure) return;
  if (!r119GatewaysData) {
    r119GatewaysData = await fetchR119PaymentGateways();
    if (accessFailure) return;
  }
  renderR119TopupBox();
  mountR119TopupBox('account');
}

function ensureR119TopupBox() {
  let box = document.getElementById('r119-topup-box');
  if (box && typeof box.append === 'function') {
    mountR119TopupBox(activePanel);
    return box;
  }
  const host = r119TopupTargetHost(activePanel);
  if (!host || typeof host.append !== 'function') return null;
  box = document.createElement('div');
  box.id = 'r119-topup-box';
  box.className = 'card fb-card';
  box.hidden = true;
  host.append(box);
  return box;
}

function renderR119OrderNode() {
  if (!r119TopupOrder) return null;
  const order = r119TopupOrder;
  const wrap = document.createElement('div');
  wrap.id = 'r119-topup-order';
  wrap.className = 'r114-preview-box';
  const orderId = order.payment_id ?? order.id ?? '';
  const rawState = order.state ?? order.status;
  const stateLabel = r119TopupStates[rawState] ?? rawState ?? 'неизвестно';
  const title = document.createElement('h3');
  title.textContent = `Заявка на пополнение (${stateLabel})`;
  wrap.append(title);
  const amtLine = document.createElement('p');
  const orderCredits = order.credit_units ?? order.credits;
  const creditsPart = orderCredits !== undefined && orderCredits !== null
    ? ` → ${orderCredits} ${order.unit || 'токенов'}`
    : '';
  amtLine.textContent = `Сумма: ${r119FormatMinor(order.amount_minor ?? order.amount, order.currency)}${creditsPart}`;
  wrap.append(amtLine);
  if (orderId) {
    const idLine = document.createElement('p');
    idLine.className = 'muted';
    idLine.textContent = `ID платежа: ${orderId}`;
    wrap.append(idLine);
  }
  if (order.expires_at) {
    const expLine = document.createElement('p');
    expLine.className = 'muted';
    expLine.textContent = `Действует до: ${order.expires_at}`;
    wrap.append(expLine);
  }
  const actions = document.createElement('div');
  actions.className = 'actions';
  if (typeof order.checkout_url === 'string' && /^https:\/\//i.test(order.checkout_url)) {
    const link = document.createElement('a');
    link.href = order.checkout_url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = 'Перейти к оплате';
    actions.append(link);
  }
  if (orderId) {
    const checkBtn = document.createElement('button');
    checkBtn.id = 'r119-check-order';
    checkBtn.type = 'button';
    checkBtn.disabled = r119TopupPending || !!accessFailure;
    checkBtn.textContent = 'Проверить статус';
    checkBtn.onclick = () => void refreshR119Order(orderId);
    actions.append(checkBtn);
  }
  if (actions.childNodes.length) wrap.append(actions);
  return wrap;
}

function renderR119TopupBox() {
  const box = ensureR119TopupBox();
  if (!box) return;
  if (!r119GatewaysData) {
    box.replaceChildren();
    box.hidden = true;
    return;
  }
  box.hidden = false;
  box.replaceChildren();
  const heading = document.createElement('h2');
  heading.textContent = 'Пополнение баланса';
  box.append(heading);

  if (r119GatewaysData._error) {
    const errP = document.createElement('p');
    errP.id = 'r119-topup-status';
    errP.className = 'notice';
    errP.dataset.error = 'true';
    errP.setAttribute('role', 'status');
    errP.textContent = r119GatewaysData._error;
    box.append(errP);
    const ord = renderR119OrderNode();
    if (ord) box.append(ord);
    return;
  }

  const gateways = Array.isArray(r119GatewaysData.gateways) ? r119GatewaysData.gateways : [];
  const presets = Array.isArray(r119GatewaysData.presets) ? r119GatewaysData.presets : [];
  const readyGateways = gateways.filter(g => g && g.enabled !== false && (g.availability ? g.availability === 'ready' : g.deployment_available !== false));

  if (!readyGateways.length) {
    const msgP = document.createElement('p');
    msgP.id = 'r119-topup-message';
    msgP.className = 'notice';
    msgP.textContent = r119GatewaysData.message || 'На данный момент пополнения не принимаются';
    box.append(msgP);
    if (r119TopupStatusText) {
      const st = document.createElement('p');
      st.id = 'r119-topup-status';
      st.className = 'notice';
      st.dataset.error = r119TopupStatusError ? 'true' : 'false';
      st.setAttribute('role', 'status');
      st.textContent = r119TopupStatusText;
      box.append(st);
    }
    const ord = renderR119OrderNode();
    if (ord) box.append(ord);
    return;
  }

  if (r119GatewaysData.message) {
    const msgP = document.createElement('p');
    msgP.id = 'r119-topup-message';
    msgP.className = 'notice';
    msgP.textContent = r119GatewaysData.message;
    box.append(msgP);
  }

  const selectedGateway = readyGateways.find(g => g.id === r119SelectedGatewayId) ?? readyGateways[0];
  r119SelectedGatewayId = selectedGateway.id;

  const gwRow = document.createElement('div');
  gwRow.id = 'r119-gateway-buttons';
  gwRow.className = 'actions';
  for (const gw of readyGateways) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.dataset.gatewayId = gw.id;
    btn.disabled = r119TopupPending || !!accessFailure;
    btn.textContent = `${gw.display_name || gw.id} (${gw.currency})`;
    if (gw.id === selectedGateway.id) {
      btn.className = 'primary';
      btn.setAttribute('aria-pressed', 'true');
    } else {
      btn.setAttribute('aria-pressed', 'false');
    }
    btn.onclick = () => {
      if (r119SelectedGatewayId === gw.id) return;
      r119SelectedGatewayId = gw.id;
      r119TopupStatusText = '';
      r119TopupStatusError = false;
      renderR119TopupBox();
    };
    gwRow.append(btn);
  }
  box.append(gwRow);

  const gwPresets = presets
    .filter(p => p && p.gateway_id === selectedGateway.id && (p.enabled ?? p.active ?? true))
    .sort((a, b) => ((a.position ?? a.order ?? 0) - (b.position ?? b.order ?? 0)) || String(a.id).localeCompare(String(b.id)));

  const presetRow = document.createElement('div');
  presetRow.id = 'r119-preset-buttons';
  presetRow.className = 'actions';
  if (!gwPresets.length && !selectedGateway.custom_enabled) {
    const emptyP = document.createElement('p');
    emptyP.className = 'muted';
    emptyP.textContent = 'Доступных сумм для выбранного шлюза пока нет.';
    box.append(emptyP);
  } else {
    for (const p of gwPresets) {
      const minor = p.amount_minor ?? p.minor_amount ?? p.amount;
      const cur = p.currency || selectedGateway.currency;
      const pBtn = document.createElement('button');
      pBtn.type = 'button';
      pBtn.dataset.presetId = p.id;
      pBtn.disabled = r119TopupPending || !!accessFailure;
      const creditsText = p.credit_units !== undefined && p.credit_units !== null
        ? ` · ${p.credit_units} ${p.unit || 'токенов'}`
        : '';
      pBtn.textContent = `${r119FormatMinor(minor, cur)}${creditsText}`;
      pBtn.onclick = () => void submitR119Topup({ gateway: selectedGateway, preset: p });
      presetRow.append(pBtn);
    }
    if (gwPresets.length) box.append(presetRow);
  }

  if (selectedGateway.custom_enabled) {
    const form = document.createElement('form');
    form.id = 'r119-custom-form';
    form.className = 'form-field';
    const lbl = document.createElement('label');
    lbl.htmlFor = 'r119-custom-amount';
    const curLabel = selectedGateway.currency === 'RUB' ? '₽' : selectedGateway.currency;
    lbl.textContent = `Своя сумма (${curLabel}, от ${r119FormatMinor(selectedGateway.minimum_minor, selectedGateway.currency)} до ${r119FormatMinor(selectedGateway.maximum_minor, selectedGateway.currency)})`;
    const inp = document.createElement('input');
    inp.id = 'r119-custom-amount';
    inp.type = 'text';
    inp.inputMode = selectedGateway.currency === 'XTR' ? 'numeric' : 'decimal';
    inp.autocomplete = 'off';
    inp.disabled = r119TopupPending || !!accessFailure;
    inp.value = r119CustomDraftValue;
    inp.oninput = () => { r119CustomDraftValue = inp.value; };
    const submitBtn = document.createElement('button');
    submitBtn.id = 'r119-custom-submit';
    submitBtn.type = 'submit';
    submitBtn.className = 'primary';
    submitBtn.disabled = r119TopupPending || !!accessFailure;
    submitBtn.textContent = 'Пополнить на свою сумму';
    form.onsubmit = event => {
      event.preventDefault();
      const parsedMinor = r119ParseCustomMinor(inp.value, selectedGateway.currency);
      if (!parsedMinor) {
        r119TopupStatusText = selectedGateway.currency === 'XTR'
          ? 'Введите целое положительное число XTR.'
          : 'Введите положительную сумму (до 2 знаков после запятой).';
        r119TopupStatusError = true;
        renderR119TopupBox();
        return;
      }
      void submitR119Topup({ gateway: selectedGateway, amountMinor: parsedMinor });
    };
    form.append(lbl, inp, submitBtn);
    box.append(form);
  }

  const st = document.createElement('p');
  st.id = 'r119-topup-status';
  st.className = 'notice';
  st.dataset.error = r119TopupStatusError ? 'true' : 'false';
  st.setAttribute('role', 'status');
  st.setAttribute('aria-live', 'polite');
  st.textContent = r119TopupStatusText;
  box.append(st);

  const ord = renderR119OrderNode();
  if (ord) box.append(ord);
}

async function submitR119Topup({ gateway, preset = null, amountMinor = null }) {
  if (r119TopupPending || !token || accessFailure) return;
  const payload = {
    gateway_id: gateway.id,
    currency: gateway.currency,
    ...(gateway.revision !== undefined && gateway.revision !== null ? { expected_revision: String(gateway.revision) } : {}),
    ...(preset ? { preset_id: preset.id } : { amount_minor: amountMinor }),
  };
  const serialized = JSON.stringify(payload);
  if (!r119TopupOp || r119TopupOp.payload !== serialized) {
    r119TopupOp = { payload: serialized, key: crypto.randomUUID() };
  }
  const currentOp = r119TopupOp;
  r119TopupPending = true;
  r119TopupStatusText = 'Создание заявки на пополнение…';
  r119TopupStatusError = false;
  renderR119TopupBox();
  try {
    const order = await r119TopupRequest('/api/v1/topups', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Idempotency-Key': currentOp.key,
      },
      body: serialized,
    });
    if (accessFailure) return;
    r119TopupOp = null;
    r119TopupOrder = order;
    const rawState = order.state ?? order.status;
    r119TopupStatusText = `Счёт сформирован: ${r119TopupStates[rawState] ?? rawState ?? 'принят'}.`;
    r119TopupStatusError = false;
  } catch (error) {
    if (accessFailure) return;
    const codePart = error?.code ? ` (${error.code})` : '';
    r119TopupStatusText = `${error?.message || 'Не удалось создать пополнение.'}${codePart}`;
    r119TopupStatusError = true;
  } finally {
    r119TopupPending = false;
    if (!accessFailure) renderR119TopupBox();
  }
}

async function refreshR119Order(orderId) {
  if (r119TopupPending || !token || accessFailure) return;
  r119TopupPending = true;
  r119TopupStatusText = 'Проверка статуса платежа…';
  r119TopupStatusError = false;
  renderR119TopupBox();
  try {
    const order = await r119TopupRequest('/api/v1/topups/' + encodeURIComponent(orderId));
    if (accessFailure) return;
    r119TopupOrder = order;
    const rawState = order.state ?? order.status;
    r119TopupStatusText = `Статус платежа: ${r119TopupStates[rawState] ?? rawState ?? 'неизвестно'}.`;
    r119TopupStatusError = false;
  } catch (error) {
    if (accessFailure) return;
    const codePart = error?.code ? ` (${error.code})` : '';
    r119TopupStatusText = `${error?.message || 'Не удалось проверить статус платежа.'}${codePart}`;
    r119TopupStatusError = true;
  } finally {
    r119TopupPending = false;
    if (!accessFailure) renderR119TopupBox();
  }
}

async function showBalance(target = 0) {
  const revision = ++balanceRevision;
  const walletPromise = request('/api/v1/wallet').then(r => r.json()).catch(error => {
    if (!accessFailure) {
      const av = document.querySelector('#available');
      const rs = document.querySelector('#reserved');
      if (av) av.textContent = 'Не удалось загрузить';
      if (rs) rs.textContent = 'Не удалось загрузить';
      window.R124UserSections?.updateWalletError?.(error);
    }
    throw error;
  });
  const [wallet, history, gatewaysPayload] = await Promise.all([
    walletPromise,
    request('/api/v1/stars/payments?page=' + target).then(r => r.json()),
    fetchR119PaymentGateways(),
  ]);
  if (revision !== balanceRevision) return;
  const w = wallet?.data ?? wallet;
  document.querySelector('#available').textContent = w?.available ?? 'Не удалось загрузить';
  document.querySelector('#reserved').textContent = w?.reserved ?? 'Не удалось загрузить';
  window.R124UserSections?.updateWallet?.(w);
  r119GatewaysData = gatewaysPayload;
  renderR119TopupBox();
  buyStars.hidden = !history.checkout_enabled || !telegram?.openInvoice || !telegram.isVersionAtLeast('6.1');
  document.querySelector('#stars-pack').hidden = buyStars.hidden;
  document.querySelector('#stars-history').replaceChildren(...(history.payments.length
    ? history.payments.map(p => listItem(new Date(p.created_at).toLocaleString('ru-RU') +
      ' · ' + p.amount + ' ' + p.currency + ' · ' + (paymentStates[p.status] ?? p.status)))
    : [listItem('Платежей пока нет.')]));
  paymentPage = target;
  document.querySelector('#stars-prev').hidden = target === 0;
  document.querySelector('#stars-next').hidden = !history.has_more;
}

buyStars.onclick = async () => {
  if (buyStars.disabled) return;
  buyStars.disabled = true;
  invoiceNotice.textContent = '';
  try {
    const invoice = await (await request('/api/v1/stars/invoices', {method: 'POST'})).json();
    telegram.openInvoice(invoice.url, async outcome => {
      invoiceNotice.textContent = outcome === 'cancelled' ? 'Окно оплаты закрыто.' : '';
      try { await showBalance(); } catch (error) { showError(error); }
      finally { buyStars.disabled = !!accessFailure; }
    });
  } catch (error) {
    invoiceNotice.textContent = 'Не удалось открыть счёт. ' + error.message;
    buyStars.disabled = !!accessFailure;
  }
};
document.querySelector('#stars-prev').onclick = () => showBalance(paymentPage - 1).catch(showError);
document.querySelector('#stars-next').onclick = () => showBalance(paymentPage + 1).catch(showError);
document.querySelector('#stars-refresh').onclick = () => showBalance().catch(showError);

function showError(error) {
  status.dataset.error = userSignedOut ? 'false' : 'true';
  status.textContent = (accessFailure ?? error).message;
}

async function download(work) {
  const response = await request('/api/v1/works/' + encodeURIComponent(work.kind) + '/' + work.id);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] ?? 'darkflow';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

const previewFormats = {
  image: ['img', 'image/png'],
  video: ['video', 'video/mp4'],
  audio: ['audio', 'audio/mpeg'],
  music: ['audio', 'audio/mpeg'],
};

function closePreview() {
  previewRevision++;
  if (!openPreview) return;
  openPreview.container.replaceChildren();
  openPreview.button.textContent = 'Просмотр';
  openPreview.message.textContent = '';
  URL.revokeObjectURL(openPreview.url);
  openPreview = null;
}

function appendPreview(item, work) {
  const [tag, contentType] = previewFormats[work.kind];
  const button = document.createElement('button');
  button.textContent = 'Просмотр';
  const container = document.createElement('div');
  const message = document.createElement('p');
  message.className = 'notice';
  message.setAttribute('role', 'status');
  button.onclick = async () => {
    if (openPreview?.button === button) {
      closePreview();
      return;
    }
    closePreview();
    const revision = previewRevision;
    button.disabled = true;
    message.textContent = 'Загружаем результат…';
    try {
      const response = await request('/api/v1/works/' + encodeURIComponent(work.kind) + '/' + work.id);
      const file = await response.blob();
      if (revision !== previewRevision) return;
      const jpeg = tag === 'img' && response.headers.get('Content-Disposition')?.endsWith('.jpg"');
      const url = URL.createObjectURL(file.slice(0, file.size, jpeg ? 'image/jpeg' : contentType));
      const media = document.createElement(tag);
      if (tag === 'img') media.alt = 'Результат генерации';
      else {
        media.controls = true;
        if (tag === 'video') media.playsInline = true;
      }
      media.onerror = () => { message.textContent = 'Этот результат можно скачать для просмотра.'; };
      media.src = url;
      container.replaceChildren(media);
      openPreview = {url, container, button, message};
      button.textContent = 'Закрыть просмотр';
    } catch (error) {
      if (revision === previewRevision) message.textContent = error.message;
    } finally {
      button.disabled = false;
      if (message.textContent === 'Загружаем результат…') message.textContent = '';
    }
  };
  item.append(button, message, container);
}

async function showWorks(target) {
  const revision = ++worksRevision;
  closePreview();
  works.replaceChildren();
  const data = await (await request('/api/v1/works?page=' + Math.floor(target / 2))).json();
  if (revision !== worksRevision) return;
  const visibleWorks = data.works.slice((target % 2) * 5, (target % 2) * 5 + 5);
  for (const work of visibleWorks) {
    const kinds = { image: 'Изображение', video: 'Видео', audio: 'Аудио', chat: 'Текст', music: 'Музыка' };
    const states = { queued: 'В очереди', dispatching: 'Выполняется', succeeded: 'Готово',
      failed: 'Ошибка', cancelled: 'Отменено', uncertain: 'Требует проверки' };
    const label = kinds[work.kind] ?? work.kind;
    const state = states[work.status] ?? work.status;
    const price = work.price === null ? 'Цена недоступна' : work.price + ' кредитов';
    const item = listItem([label, work.model, state, price].filter(Boolean).join(' · '));
    item.id = 'work-' + work.id;
    if (work.prompt) {
      const prompt = document.createElement('p');
      prompt.textContent = 'Запрос: ' + work.prompt;
      item.append(prompt);
      if (work.kind === 'image' && work.model === 'flux-schnell') {
        const similar = document.createElement('button');
        similar.textContent = 'Создать похожее';
        similar.onclick = () => {
          const form = generationForm(work.model, 'images.generate');
          form.elements.prompt.value = work.prompt;
          form.elements.prompt.dispatchEvent(new Event('input'));
          similar.replaceWith(form);
        };
        item.append(similar);
      }
    }
    const historyButton = document.createElement('button');
    historyButton.textContent = 'История';
    const details = document.createElement('ul');
    historyButton.onclick = async () => {
      try {
        const data = await (await request('/api/v1/works/' + encodeURIComponent(work.kind) + '/' + work.id + '/timeline')).json();
        details.replaceChildren(...data.events.map(event => listItem(event.label + (event.at ? ' · ' + event.at : ''))));
      } catch (error) { showError(error); }
    };
    if (work.kind !== 'music') item.append(historyButton, details);
    if (work.available) {
      if (previewFormats[work.kind]) appendPreview(item, work);
      const button = document.createElement('button');
      button.textContent = 'Скачать';
      button.onclick = () => download(work).catch(showError);
      item.append(button);
    }
    works.append(item);
  }
  if (!visibleWorks.length) works.append(listItem('Работ пока нет.'));
  page = target;
  document.querySelector('#previous').disabled = !page;
  document.querySelector('#next').disabled = target % 2 === 0 ? data.works.length <= 5 : data.works.length < 10;
}

function generationForm(model, operation, voices) {
  const form = document.querySelector('#image-form').content.firstElementChild.cloneNode(true);
  if (operation === 'video') form.querySelector('label span').textContent = 'Описание видео';
  if (operation === 'audio.generate') {
    form.querySelector('label span').textContent = 'Описание трека';
    form.elements.prompt.maxLength = 5000;
  }
  let voice;
  if (operation === 'audio.speech') {
    form.querySelector('label span').textContent = 'Текст для озвучки';
    const label = document.createElement('label');
    label.textContent = 'Голос';
    voice = document.createElement('select');
    for (const entry of voices) voice.add(new Option(entry.title, entry.voice_id));
    voice.onchange = invalidate;
    label.append(voice);
    form.prepend(label);
  }
  const prompt = form.elements.prompt;
  const calculate = form.querySelector('[type=submit]');
  const confirm = form.querySelector('[type=button]');
  const message = form.querySelector('[role=status]');
  let quote;
  let revision = 0;

  function invalidate() {
    revision++;
    quote = null;
    confirm.hidden = true;
    calculate.disabled = !prompt.value.trim();
    message.textContent = '';
  }
  prompt.oninput = invalidate;
  form.onsubmit = async event => {
    event.preventDefault();
    if (calculate.disabled || prompt.disabled) return;
    invalidate();
    const requested = revision;
    calculate.disabled = true;
    message.textContent = 'Рассчитываем стоимость…';
    try {
      const response = await request('/api/v1/quotes', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model, prompt: prompt.value, ...(voice ? { voice: voice.value } : {}) }),
      });
      const result = await response.json();
      if (requested !== revision) return;
      quote = result;
      const priceLabel = quote.price.estimate ? 'Оценка' : 'Стоимость';
      message.textContent = `${priceLabel}: ${quote.price.total} токенов.`;
      confirm.textContent = `Подтвердить за ${quote.price.total} токенов`;
      confirm.hidden = false;
    } catch (error) {
      if (requested === revision) {
        message.textContent = error.message;
        calculate.disabled = false;
      }
    }
  };
  confirm.onclick = async () => {
    if (!quote || confirm.disabled) return;
    confirm.disabled = prompt.disabled = true;
    if (voice) voice.disabled = true;
    message.textContent = 'Отправляем задание…';
    try {
      const response = await request('/api/v1/jobs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Idempotency-Key': quote.quote_id },
        body: JSON.stringify({ quote_id: quote.quote_id }),
      });
      prompt.value = '';
      invalidate();
      message.textContent = 'Задание принято.';
      if (operation === 'audio.generate') {
        form.replaceWith(document.createTextNode('Попытка использована.'));
        navigate('library');
      } else if (operation !== 'images.generate') {
        const job = await response.json();
        selectPanel('library');
        await openJob(job.id);
      }
    } catch (error) {
      if (error.status === 409) {
        invalidate();
        message.textContent = 'Рассчитайте стоимость заново.';
      } else {
        message.textContent = error.message;
      }
    } finally {
      confirm.disabled = prompt.disabled = false;
      if (voice) voice.disabled = false;
    }
  };
  return form;
}

const consentPanel = document.querySelector('#consent');
const consentAccept = document.querySelector('#accept-consent');
const navigation = document.querySelector('nav');
let presentedTerms;

function offerConsent(docs) {
  presentedTerms = docs;
  selectPanel('consent'); navigation.hidden = true; consentPanel.hidden = false;
  showDocuments(document.querySelector('#consent-documents'),docs);
  document.querySelector('#consent-terms-read').checked = false;
  document.querySelector('#consent-privacy-read').checked = false;
  consentAccept.disabled = true;
  status.textContent = 'Прочитайте оба документа и подтвердите актуальное согласие.';
}
for (const id of ['consent-terms-read','consent-privacy-read']) document.querySelector('#'+id).onchange = () => {
  consentAccept.disabled = !document.querySelector('#consent-terms-read').checked || !document.querySelector('#consent-privacy-read').checked;
};

function showDocuments(container, docs) {
  const version = document.createElement('p');
  version.textContent = 'Версия документов ' + docs.version + (docs.test_only ? ' · Тестовые документы' : '');
  container.replaceChildren(version);
  for (const [field, label] of [['terms', 'Условия использования'], ['privacy', 'Обработка данных']]) {
    const details = document.createElement('details');
    const title = document.createElement('summary');
    const text = document.createElement('div'); text.className='legal-copy';
    title.textContent = label;
    const meta = docs.documents?.find(d => d.kind === field);
    if (window.renderLegal) window.renderLegal(text,{...meta,markdown:docs[field]}); else text.textContent = docs[field];
    if (meta) { const hash = document.createElement('p'); hash.textContent = 'Версия '+meta.version_id+' · SHA-256 '+meta.hash; details.append(hash); }
    details.append(title, text);
    container.append(details);
  }
}

async function showProfile() {
  const session = token;
  const notice = document.querySelector('#profile-status');
  const docs = document.querySelector('#profile-documents');
  notice.textContent = 'Загружаем профиль…';
  docs.replaceChildren();
  try {
    const raw = await (await request('/api/v1/profile')).json();
    if (token !== session || accessFailure) return;
    const profile = raw?.data ?? raw;
    notice.textContent = 'Telegram ID: ' + profile.telegram_id +
      (profile.terms_accepted === false ? ' · Требуется согласие' : ' · Условия приняты');
    window.R124UserSections?.renderProfileMeta?.(profile);
    if (profile.documents) showDocuments(docs, profile.documents);
  } catch (error) {
    notice.textContent = error.message;
    if (token === session && !accessFailure) {
      window.R124UserSections?.renderProfileError?.(error);
    }
  }
}

document.querySelector('#reload-profile').onclick = () => { if (token) void showProfile(); };

async function start(termsVersion) {
  if (logoutPending || accessFailure) return;
  telegram?.ready();
  if (!telegram?.initData) {
    status.textContent = 'Откройте приложение кнопкой «Приложение» в сообщении бота Telegram.';
    return;
  }
  // initData is single-use. Resume only the session for this launch in this tab.
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(telegram.initData));
  const launch = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
  userLaunch = launch;
  if (sessionStorage.getItem('miniapp.user.logout') === launch) {
    userSignedOut = true;
    clearAccess(Error(logoutMessage));
    status.dataset.error = 'false';
    return;
  }
  sessionStorage.removeItem('miniapp.user.logout');
  let saved;
  try { saved = JSON.parse(sessionStorage.getItem('miniapp.user.session')); } catch { sessionStorage.removeItem('miniapp.user.session'); }
  if (saved?.launch === launch) token = saved.token;
  if (!token) {
    history.replaceState({ ...history.state, jobId: null }, '');
    try {
      const session = await request('/api/v1/session', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({initData: telegram.initData, requested_scope: 'user', origin: location.origin, terms_version: termsVersion?.version ?? termsVersion ?? null, ...(termsVersion?.documents ? {documents:termsVersion.documents.map(({kind,version_id,hash})=>({kind,version_id,hash}))} : {})}),
      });
      const identity = await session.json();
      if (accessFailure) throw accessFailure;
      token = identity.token;
    } catch (error) {
      if (!error.documents) throw error;
      selectPanel('consent');
      navigation.hidden = true;
      status.textContent = error.message;
      consentPanel.hidden = false;
      showDocuments(document.querySelector('#consent-documents'), error.documents);
      offerConsent(error.documents);
      return;
    }
    sessionStorage.setItem('miniapp.user.session', JSON.stringify({ launch, token }));
  }
  if (activePanel === 'consent') {
    consentPanel.hidden = true;
    navigation.hidden = false;
    selectPanel('home');
  }
  // The user may select a panel while authentication is still pending.
  window.R117StudiosUser?.init?.({
    request,
    getToken: () => token,
    onAuthFailure: clearAccess,
    navigate,
    selectPanel,
    refreshWallet: () => showBalance().catch(() => {}),
  });
  window.R124UserSections?.init?.({
    request,
    getToken: () => token,
    isAuthenticated: () => Boolean(token && !accessFailure),
    navigate,
    selectPanel,
    offerConsent,
    clearAccess,
    applyTheme: t => { wantedTheme = t; applyTheme(t); return saveTheme(); },
    getTheme: () => document?.documentElement?.dataset?.theme || 'dark',
    showError,
    refreshTopup: ensureR119TopupForAccount,
  });
  if (activePanel === 'support') { if (window.R122SupportUser) window.R122SupportUser.load(); else void showSupport(); }
  if (activePanel === 'profile') void showProfile();
  if (activePanel === 'account') { window.R124UserSections?.loadAccount?.(); void ensureR119TopupForAccount(); }
  if (activePanel === 'history') window.R124UserSections?.loadHistory?.({ preserveState: false });
  if (activePanel === 'information') window.R124UserSections?.renderInformation?.();
  if (activePanel === 'help') window.R124UserSections?.loadHelp?.();
  if (activePanel === 'referral') { if (window.R118ReferralsUser) window.R118ReferralsUser.load(); else void showReferral(); }
  if (activePanel === 'studio') window.R117StudiosUser?.renderStudiosHub?.();
  if (activePanel === 'work-library') window.R117StudiosUser?.openLibrary?.({ preserveState: true });
  if (activePanel === 'administration') void showAdministration();
  const [wallet, catalogue, settings] = await Promise.all([
    request('/api/v1/wallet').then(response => response.json()).catch(error => {
      if (!accessFailure) {
        const av = document.querySelector('#available');
        const rs = document.querySelector('#reserved');
        if (av) av.textContent = 'Не удалось загрузить';
        if (rs) rs.textContent = 'Не удалось загрузить';
        window.R124UserSections?.updateWalletError?.(error);
      }
      throw error;
    }),
    request('/api/v1/catalogue').then(response => response.json()),
    request('/api/v1/settings').then(response => response.json()),
    showWorks(0),
  ]);
  if (accessFailure) throw accessFailure;
  const w = wallet?.data ?? wallet;
  document.querySelector('#available').textContent = w?.available ?? 'Не удалось загрузить';
  document.querySelector('#reserved').textContent = w?.reserved ?? 'Не удалось загрузить';
  window.R124UserSections?.updateWallet?.(w);
  window.R124UserSections?.loadHomeRecent?.();
  window.R122SupportUser?.refreshBadge?.();
  applyTheme(settings.theme);
  window.R124UserSections?.updateThemeState?.(settings.theme);
  themeInputs.forEach(input => input.disabled = !!accessFailure);
  renderCatalogue(catalogue);
  status.dataset.error = 'false';
  status.textContent = 'Подключено';
  logoutButton.hidden = false;
  logoutButton.disabled = false;
  document.querySelectorAll('[data-library-kind]').forEach(button => { button.disabled = false; });
  if (!document.querySelector('#balance').hidden) await showBalance();
  if (history.state?.jobId) {
    selectPanel('library');
    await openJob(history.state.jobId);
  }
}

const studioSelect = document.querySelector('#studio-select');
const catalogueEmpty = document.querySelector('#catalogue-empty');
let catalogueEntries = [];

function filterStudios() {
  const studio = studioSelect.value || '';
  let visible = 0;
  for (const {item, operation, unavailable} of catalogueEntries) {
    // Provider availability has no studio attribution. Keep uncertainty visible
    // across filters rather than presenting an unavailable catalogue as empty.
    item.hidden = !unavailable && Boolean(studio) && operation !== studio;
    if (!item.hidden) visible++;
  }
  catalogueEmpty.hidden = visible > 0;
}
studioSelect.onchange = filterStudios;

function renderCatalogue(catalogue) {
  const models = document.querySelector('#models');
  models.replaceChildren();
  catalogueEntries = [];
  for (const model of catalogue.models) {
    const item = listItem(model.aggregator + ' · ' + model.title);
    if (model.music_card) {
      const limits = document.createElement('small');
      limits.textContent = 'Тестовый пилот без оплаты · Одна попытка · Один MP3 · До 5000 символов · Хранение 7 дней · Отдельный тестовый баланс. Лицензия не указана.';
      item.append(limits);
      if (model.music_card.used) item.append(document.createTextNode('Попытка использована.'));
      else {
        const choose = document.createElement('button');
        choose.textContent = 'Выбрать ' + model.title;
        choose.onclick = () => choose.replaceWith(generationForm(model.id, model.operation));
        item.append(choose);
      }
    }
    if (model.speech_card) {
      const { model: id, voices } = model.speech_card;
      if (voices.length) {
        const select = document.createElement('button');
        select.textContent = 'Выбрать голос';
        select.onclick = () => select.replaceWith(generationForm(id, model.operation, voices));
        item.append(select);
      } else {
        item.append(document.createTextNode(' · Нет доступных голосов'));
      }
    }
    const card = model.image_card ?? model.video_card;
    if (card) {
      const parameters = document.createElement('small');
      parameters.textContent = card.label;
      item.append(parameters);
      if (model.video_card) {
        const select = document.createElement('button');
        select.textContent = 'Выбрать ' + model.title;
        select.onclick = () => select.replaceWith(generationForm(model.id, model.operation));
        item.append(select);
      } else {
        item.append(generationForm(model.id, model.operation));
      }
    }
    models.append(item);
    catalogueEntries.push({item, operation: model.operation});
  }
  for (const [name, available] of Object.entries(catalogue.availability)) {
    if (!available) {
      const item = listItem(name + ' · каталог временно недоступен');
      models.append(item);
      catalogueEntries.push({item, unavailable: true});
    }
  }
  studioSelect.disabled = false;
  filterStudios();
}


function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  for (const input of themeInputs) input.checked = input.value === theme;
}

async function saveTheme() {
  retryTheme.hidden = true;
  themeInputs.forEach(input => input.disabled = true);
  themeStatus.dataset.error = 'false';
  themeStatus.textContent = 'Сохраняем…';
  try {
    await request('/api/v1/settings', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ theme: wantedTheme }),
    });
    themeStatus.textContent = 'Тема сохранена.';
    window.R124UserSections?.updateThemeState?.(wantedTheme);
    return true;
  } catch (error) {
    themeStatus.dataset.error = 'true';
    themeStatus.textContent = 'Не удалось сохранить тему. ' + error.message;
    retryTheme.hidden = false;
    return false;
  } finally {
    themeInputs.forEach(input => input.disabled = !!accessFailure);
  }
}

for (const input of themeInputs) input.onchange = () => {
  wantedTheme = input.value;
  applyTheme(wantedTheme);
  saveTheme();
};
retryTheme.onclick = saveTheme;

// R1-06 library. Legacy showWorks/job workflows remain separate.
const r106Titles = {image:'Фото',video:'Видео',audio:'Озвучка текста',music:'Музыка'};
function r106Element(id) { return document.getElementById(id); }
function r106Price(price) {
  if (!price) return 'Цена неизвестна';
  const amount = typeof price.amount === 'string' ? price.amount : null;
  const exact = amount === null ? '' : amount + (price.unit ? ' ' + price.unit : '');
  if (price.funding === 'grant') return exact ? exact + ' · Грант' : 'Грант · Цена неизвестна';
  if (price.funding === 'free') return exact ? exact + ' · Бесплатно' : 'Бесплатно';
  if (amount === null) return 'Цена неизвестна';
  if (price.funding === 'unknown') return exact + ' · Источник финансирования неизвестен';
  return exact + (price.funding === 'mixed' ? ' · Смешанная оплата' : ' · Оплачено');
}
function clearR106Media() {
  r106Element('work-media-preview').replaceChildren();
  for (const url of r106URLs) URL.revokeObjectURL(url);
  r106URLs.clear();
}
function clearR106Library() {
  r106Revision++;
  clearR106Media();
  r106Pages = []; r106Kind = undefined; r106Work = undefined;
  r106Draft = undefined; r106Quote = undefined; r106Index = 0; r106ListScroll = 0;
  for (const id of ['work-list-items','work-draft-warnings']) r106Element(id).replaceChildren();
  for (const id of ['work-list-status','work-detail-status','work-detail-meta','work-detail-price',
    'work-detail-prompt','work-detail-inputs','work-media-status','work-draft-status','work-new-price']) r106Element(id).textContent = '';
  for (const id of ['work-draft-prompt','work-draft-params']) r106Element(id).value = '';
  for (const id of ['work-detail-body','work-draft-form','work-new-quote','work-list-prev','work-list-next','work-list-retry']) r106Element(id).hidden = true;
}
function r106Switch(panel) {
  r106Revision++;
  clearR106Media();
  closePreview();
  selectPanel(panel);
}
function r106Current(revision, session, panel) {
  return revision === r106Revision && session === token && !!token && !accessFailure && activePanel === panel;
}
function r106Path(work) {
  return '/api/v1/works/' + encodeURIComponent(work.kind) + '/' + encodeURIComponent(work.id);
}
function r106Failure(error) {
  if (error.status === 410) return 'Файл больше недоступен. История работы сохранена.';
  if (error.status === 404) return 'Работа не найдена или недоступна.';
  return error.message;
}
function r106RenderList() {
  const result = r106Pages[r106Index]?.data;
  const list = r106Element('work-list-items');
  list.replaceChildren();
  if (!result) return;
  for (const work of result.items.slice(0,5)) {
    const item = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button'; button.dataset.workId = work.id;
    button.textContent = (work.excerpt || 'Без промпта') + ' | ' + r106Price(work.price);
    button.onclick = () => { void r106OpenWork(work); };
    item.append(button); list.append(item);
  }
  r106Element('work-list-status').textContent = result.items.length ? 'Страница ' + (r106Index+1) : 'Работ пока нет.';
  r106Element('work-list-prev').hidden = r106Index === 0;
  r106Element('work-list-next').hidden = !result.next_cursor;
  r106Element('work-list-retry').hidden = true;
}
async function r106LoadPage(index, cursor = null) {
  if (!token || accessFailure) return;
  r106Switch('work-list');
  const revision = r106Revision, session = token;
  r106Index = index;
  r106Element('work-list-title').textContent = 'Моя библиотека · ' + r106Titles[r106Kind];
  r106Element('work-list-items').replaceChildren();
  r106Element('work-list-status').textContent = 'Загружаем работы…';
  for (const id of ['work-list-prev','work-list-next','work-list-retry']) r106Element(id).hidden = true;
  try {
    if (!r106Pages[index]) {
      const query = new URLSearchParams({kind:r106Kind,limit:'5'});
      if (cursor) query.set('cursor', cursor);
      const data = await (await request('/api/v1/works?' + query)).json();
      if (!r106Current(revision,session,'work-list')) return;
      if (!Array.isArray(data.items)) throw Error('Некорректный ответ библиотеки.');
      r106Pages[index] = {data,cursor};
    }
    if (r106Current(revision,session,'work-list')) r106RenderList();
  } catch (error) {
    if (r106Current(revision,session,'work-list')) {
      r106Element('work-list-status').textContent = r106Failure(error);
      r106Element('work-list-retry').hidden = false;
    }
  }
}
async function r106OpenWork(reference, restore = false) {
  if (!token || accessFailure) return;
  if (!restore) r106ListScroll = window.scrollY;
  r106Switch('work-detail');
  const revision = r106Revision, session = token;
  r106Work = undefined;
  r106Element('work-detail-body').hidden = true;
  r106Element('work-detail-status').textContent = 'Загружаем карточку…';
  try {
    const work = await (await request(r106Path(reference) + '/metadata')).json();
    if (!r106Current(revision,session,'work-detail')) return;
    r106Work = work;
    r106Element('work-detail-meta').textContent = [r106Titles[work.kind], work.created_at,
      work.model?.title || work.model?.model_id, work.status].filter(Boolean).join(' · ');
    const priceSource = {quote:'Исходный расчёт',ledger:'История расчётов',legacy_unknown:'Нет подтверждённых данных'};
    r106Element('work-detail-price').textContent = 'Историческая цена: ' + r106Price(work.price) +
      ' · ' + (priceSource[work.price?.source] || 'Нет подтверждённых данных');
    r106Element('work-detail-prompt').textContent = work.prompt || '';
    r106Element('work-detail-inputs').textContent = JSON.stringify(work.inputs,null,2);
    r106Element('work-media-status').textContent = work.media?.state === 'available' ? '' : 'Файл недоступен; история сохранена.';
    for (const id of ['work-view','work-download']) r106Element(id).disabled = work.media?.state !== 'available';
    r106Element('work-repeat').disabled = false;
    r106Element('work-detail-status').textContent = '';
    r106Element('work-detail-body').hidden = false;
  } catch (error) {
    if (r106Current(revision,session,'work-detail')) r106Element('work-detail-status').textContent = r106Failure(error);
  }
}
async function r106Deliver(downloadFile) {
  if (!r106Work || !token || accessFailure) return;
  clearR106Media();
  const revision = ++r106Revision, session = token, work = r106Work;
  const current = () => r106Current(revision,session,'work-detail');
  r106Element('work-media-status').textContent = 'Загружаем файл…';
  try {
    const response = await request(r106Path(work));
    const blob = await response.blob();
    if (!current()) return;
    const url = URL.createObjectURL(blob);
    r106URLs.add(url);
    if (downloadFile) {
      const link = document.createElement('a'); link.href = url;
      const disposition = response.headers.get('Content-Disposition') || '';
      const encodedName = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
      link.download = encodedName ? decodeURIComponent(encodedName) : disposition.match(/filename="([^"]+)"/)?.[1] || 'work';
      link.click();
    } else {
      const tag = work.kind === 'image' ? 'img' : work.kind === 'video' ? 'video' : 'audio';
      const media = document.createElement(tag);
      if (tag === 'img') media.alt = 'Результат работы';
      else { media.controls = true; if (tag === 'video') media.playsInline = true; }
      media.style.maxWidth = '100%'; media.src = url;
      media.onerror = () => { if (current()) r106Element('work-media-status').textContent = 'Результат можно скачать для просмотра.'; };
      r106Element('work-media-preview').replaceChildren(media);
    }
    r106Element('work-media-status').textContent = downloadFile ? 'Файл отправлен на скачивание.' : 'Результат загружен.';
  } catch (error) { if (current()) r106Element('work-media-status').textContent = r106Failure(error); }
}
function r106ClearQuote() {
  r106Quote = undefined;
  r106Element('work-new-quote').hidden = true;
  r106Element('work-new-price').textContent = '';
}
async function r106Repeat() {
  if (!r106Work || !token || accessFailure) return;
  const work = r106Work;
  r106Switch('work-draft');
  r106Draft = undefined; r106ClearQuote();
  const revision = r106Revision, session = token;
  r106Element('work-draft-form').hidden = true;
  r106Element('work-draft-prompt').value = r106Element('work-draft-params').value = '';
  r106Element('work-draft-warnings').replaceChildren();
  r106Element('work-draft-status').textContent = 'Готовим новый черновик…';
  try {
    const result = await (await request(r106Path(work) + '/repeat', {method:'POST'})).json();
    if (!r106Current(revision,session,'work-draft')) return;
    r106Draft = structuredClone(result.draft);
    const {prompt, ...params} = r106Draft.inputs;
    r106Element('work-draft-prompt').value = prompt ?? '';
    r106Element('work-draft-params').value = JSON.stringify(params,null,2);
    r106Element('work-draft-warnings').replaceChildren(...(result.warnings || []).map(text => listItem(text)));
    r106Element('work-draft-form').hidden = false;
    r106Element('work-recalculate').disabled = false;
    r106Element('work-draft-status').textContent = 'Новый черновик готов. Запуск и списание не выполнены.';
  } catch (error) { if (r106Current(revision,session,'work-draft')) r106Element('work-draft-status').textContent = r106Failure(error); }
}
async function r106Recalculate(event) {
  event.preventDefault();
  if (!r106Draft || !r106Work || !token || accessFailure) return;
  r106ClearQuote();
  let draft;
  try {
    const params = JSON.parse(r106Element('work-draft-params').value);
    if (!params || typeof params !== 'object' || Array.isArray(params) || Object.hasOwn(params,'prompt')) throw Error();
    draft = {...structuredClone(r106Draft), inputs:{...params,prompt:r106Element('work-draft-prompt').value}};
  } catch {
    r106Element('work-draft-status').textContent = 'Параметры должны быть JSON-объектом. Промпт изменяется в отдельном поле.';
    return;
  }
  const revision = ++r106Revision, session = token;
  const current = () => r106Current(revision,session,'work-draft');
  r106Element('work-recalculate').disabled = true;
  r106Element('work-draft-status').textContent = 'Рассчитываем новую цену…';
  try {
    const response = await request(r106Path(r106Work) + '/repeat/quote', {
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(draft)});
    const result = await response.json();
    if (!current()) return;
    if (response.status !== 201 || !result.quote_id || !result.price) throw Error('Некорректный ответ нового расчёта.');
    r106Quote = result;
    r106Element('work-new-price').textContent = JSON.stringify(result.price,null,2);
    r106Element('work-new-quote').hidden = false;
    r106Element('work-draft-status').textContent = 'Новая цена рассчитана. Генерация и резервирование не выполнены.';
  } catch (error) {
    if (current()) r106Element('work-draft-status').textContent = 'Не удалось рассчитать: ' +
      ([409,422].includes(error.status) ? 'Модель или параметры больше не поддерживаются.' : r106Failure(error)) + ' Черновик сохранён.';
  } finally { if (current()) r106Element('work-recalculate').disabled = false; }
}
function r106Back() {
  if (activePanel === 'work-draft' && r106Work) { void r106OpenWork(r106Work,true); return true; }
  if (activePanel === 'work-detail') {
    const selected = r106Work?.id;
    r106Switch('work-list'); r106RenderList();
    window.scrollTo(0,r106ListScroll);
    [...r106Element('work-list-items').querySelectorAll('button')].find(button => button.dataset.workId === selected)?.focus({preventScroll:true});
    return true;
  }
  if (activePanel === 'work-list') { r106Switch('work-library'); return true; }
  return false;
}
for (const button of document.querySelectorAll('[data-library-kind]')) button.onclick = () => {
  if (!token || accessFailure) return;
  r106Kind = button.dataset.libraryKind; r106Pages = []; r106Work = undefined;
  r106Draft = undefined; r106ClearQuote();
  void r106LoadPage(0);
};
r106Element('work-list-prev').onclick = () => { void r106LoadPage(r106Index-1); };
r106Element('work-list-next').onclick = () => { void r106LoadPage(r106Index+1,r106Pages[r106Index].data.next_cursor); };
r106Element('work-list-retry').onclick = () => { void r106LoadPage(r106Index,r106Pages[r106Index-1]?.data.next_cursor); };
r106Element('work-view').onclick = () => { void r106Deliver(false); };
r106Element('work-download').onclick = () => { void r106Deliver(true); };
r106Element('work-repeat').onclick = () => { void r106Repeat(); };
r106Element('work-draft-form').onsubmit = r106Recalculate;
for (const id of ['work-draft-prompt','work-draft-params']) r106Element(id).oninput = () => {
  r106Revision++; r106ClearQuote();
  r106Element('work-draft-status').textContent = 'Черновик изменён. Нужен новый расчёт.';
  r106Element('work-recalculate').disabled = !token || !!accessFailure;
};

const tabs = [...document.querySelectorAll('[data-panel]')];
const card = document.querySelector('#job-card');
const overview = document.querySelector('#library-overview');
const jobStatus = document.querySelector('#job-status');
const jobResult = document.querySelector('#job-result');
const cancelJob = document.querySelector('#cancel-job');
const reloadJob = document.querySelector('#reload-job');
const states = {
  pending: 'Ожидает запуска', dispatching: 'Выполняется', delegated: 'Передано исполнителю',
  completed: 'Завершено', failed: 'Ошибка обработки', interrupted: 'Прервано', rejected: 'Отклонено',
  uncertain: 'Результат пока неизвестен', cancelled: 'Отменено',
};
let cardRevision = 0;

const shellParents = {studio:'home', catalogue:'studio',library:'studio','work-library':'studio','work-list':'work-library','work-detail':'work-list','work-draft':'work-detail',account:'home',balance:'account',history:'account','history-detail':'history',profile:'account',settings:'account',referral:'home',support:'home',information:'home','legal-doc':'information',help:'information',unavailable:'home',consent:'home'};
const navGroupForPanel = {
  studio: 'studio',
  catalogue: 'studio',
  'work-library': 'work-library',
  library: 'work-library',
  'work-list': 'work-library',
  'work-detail': 'work-library',
  'work-draft': 'work-library',
  support: 'support',
  information: 'information',
  'legal-doc': 'information',
  help: 'information',
};
const accountGroupPanels = new Set(['account', 'balance', 'history', 'history-detail', 'profile', 'settings', 'referral']);

function shellBack() {
  const r117Back = window.R117StudiosUser?.handleBack?.(activePanel);
  if (r117Back === true) return;
  if (typeof r117Back === 'string') { navigate(r117Back); return; }
  const r122Back = window.R122SupportUser?.handleBack?.(activePanel);
  if (r122Back === true) return;
  if (typeof r122Back === 'string') { navigate(r122Back); return; }
  if (!r106Back()) {
    const r124Back = window.R124UserSections?.handleBack?.(activePanel);
    if (r124Back === true) return;
    navigate(typeof r124Back === 'string' ? r124Back : (shellParents[activePanel] ?? 'home'));
  }
}
function selectPanel(panel) {
  if (!Object.hasOwn(shellParents, panel) && panel !== 'home') return;
  if (['studio', 'work-library', 'library'].includes(activePanel)
      && !['studio', 'work-library', 'library'].includes(panel)) {
    window.R117StudiosUser?.suspend?.();
  }
  activePanel = panel;
  for (const section of document.querySelectorAll('main > section')) section.hidden = section.id !== panel;
  const allNavButtons = [
    ...document.querySelectorAll('[data-panel]'),
    ...document.querySelectorAll('[data-nav-panel]'),
  ];
  for (const button of allNavButtons) {
    const targetPanel = button.dataset?.panel || button.dataset?.navPanel;
    if (button.classList?.contains?.('fb-nav-tab')) {
      const isActiveTab = navGroupForPanel[panel] === targetPanel;
      if (isActiveTab) {
        button.setAttribute('aria-current', 'page');
        button.dataset.navActive = 'true';
      } else {
        button.removeAttribute('aria-current');
        if (button.dataset) delete button.dataset.navActive;
      }
    } else if (button.classList?.contains?.('fb-account-pill')) {
      const isAccount = accountGroupPanels.has(panel);
      if (isAccount) {
        button.setAttribute('aria-current', 'page');
        button.dataset.active = 'true';
      } else {
        button.removeAttribute('aria-current');
        if (button.dataset) delete button.dataset.active;
      }
    } else if (targetPanel === panel) {
      button.setAttribute('aria-current', 'page');
    } else {
      button.removeAttribute('aria-current');
    }
  }
  document.querySelector('#shell-back').hidden = panel === 'home' || panel === 'consent';
  if (panel === 'home' || panel === 'consent') telegram?.BackButton?.hide();
  else telegram?.BackButton?.show();
  mountR119TopupBox(panel);
  const heading = document.querySelector('#' + panel + ' h1');
  if (heading) { heading.tabIndex = -1; heading.focus({preventScroll:true}); }
  window.scrollTo(0,0);
}
document.querySelector('#shell-back').onclick = shellBack;
telegram?.BackButton?.onClick(shellBack);

async function showReferral() {
  if (referralLoaded) return;
  if (referralRequest) return referralRequest;
  const status = document.querySelector('#referral-status');
  const retry = document.querySelector('#retry-referral');
  const copy = document.querySelector('#copy-referral');
  status.textContent = 'Загружаем код приглашения…';
  retry.hidden = true;
  retry.disabled = true;
  copy.disabled = true;
  const pending = (async () => {
    try {
      const response = await request('/api/v1/referral');
      const referral = await response.json();
      if (accessFailure) return;
      document.querySelector('#referral-code').textContent = referral.code;
      const link = document.querySelector('#referral-link');
      link.textContent = referral.link ?? '';
      link.hidden = !referral.link;
      copy.textContent = referral.link ? 'Скопировать ссылку' : 'Скопировать код';
      document.querySelector('#referrer-status').textContent = referral.has_referrer
        ? 'Вы зарегистрировались по приглашению.' : 'Вы зарегистрировались без приглашения.';
      copy.disabled = false;
      status.textContent = '';
      referralLoaded = true;
    } catch (error) {
      status.textContent = `Не удалось загрузить приглашения. ${error.message}`;
      retry.hidden = false;
    } finally {
      retry.disabled = !!accessFailure;
      if (referralRequest === pending) referralRequest = null;
    }
  })();
  referralRequest = pending;
  return pending;
}

let referralFinancePage = 0;
let referralFinanceRequest = 0;
async function loadReferralFinances(page) {
  const ownerToken = token;
  if (!ownerToken) return;
  const requestId = ++referralFinanceRequest;
  const status = document.querySelector('#referral-finances-status');
  const summary = document.querySelector('#referral-finances-summary');
  const history = document.querySelector('#referral-finances-history');
  const previous = document.querySelector('#referral-finances-prev');
  const next = document.querySelector('#referral-finances-next');
  const current = () => requestId === referralFinanceRequest && token === ownerToken;
  summary.textContent = '';
  history.replaceChildren();
  previous.hidden = next.hidden = true;
  status.textContent = 'Загружаем начисления…';
  try {
    const response = await request('/api/v1/referral/finances?page=' + page);
    const data = await response.json();
    if (!current()) return;
    referralFinancePage = data.page;
    summary.textContent = 'Приглашено: ' + data.invitee_count + ' · Доступно: ' + data.available +
      ' · Начислено: ' + data.total_rewards + ' · Долг: ' + data.debt +
      ' · ' + data.policy_version + '. ' + data.terms;
    const labels = {referral_reward: 'Начисление', referral_reversal: 'Сторно',
      referral_debt_repay: 'Погашение долга'};
    for (const item of data.history) {
      const row = document.createElement('li');
      row.textContent = labels[item.kind] + ': ' + item.amount + ' · Долг +' + item.debt_added;
      history.append(row);
    }
    status.textContent = data.history.length ? '' : 'На этой странице нет операций.';
    previous.hidden = data.page === 0;
    next.hidden = !data.has_more;
  } catch {
    if (current()) status.textContent = 'Не удалось загрузить начисления. Повторите запрос.';
  }
}
document.querySelector('#load-referral-finances').onclick = () => { void loadReferralFinances(0); };
document.querySelector('#referral-finances-prev').onclick = () => { void loadReferralFinances(referralFinancePage - 1); };
document.querySelector('#referral-finances-next').onclick = () => { void loadReferralFinances(referralFinancePage + 1); };

document.querySelector('#copy-referral').onclick = async () => {
  const result = document.querySelector('#referral-copy-status');
  try {
    const link = document.querySelector('#referral-link').textContent;
    await navigator.clipboard.writeText(link || document.querySelector('#referral-code').textContent);
    result.textContent = link ? 'Ссылка скопирована.' : 'Код скопирован.';
  } catch {
    result.textContent = 'Не удалось скопировать. Выделите ссылку или код вручную.';
  }
};
document.querySelector('#retry-referral').onclick = () => { void showReferral(); };

async function showJobs() {
  const { jobs } = await (await request('/api/v1/jobs')).json();
  if (accessFailure) return;
  document.querySelector('#jobs-title').hidden = jobs.length === 0;
  document.querySelector('#jobs').replaceChildren(...jobs.map(job => {
    const item = listItem(job.model + ' · ' + (states[job.state] ?? job.state));
    const open = document.createElement('button');
    open.textContent = 'Открыть задание ' + job.id;
    open.onclick = () => openJob(job.id);
    item.append(open);
    return item;
  }));
}

async function openJob(id, cancel = false) {
  const revision = ++cardRevision;
  history.replaceState({ ...history.state, jobId: id }, '');
  overview.hidden = true;
  card.hidden = false;
  document.querySelector('#job-id').textContent = id;
  cancelJob.hidden = true;
  jobResult.hidden = true;
  reloadJob.disabled = true;
  jobStatus.textContent = cancel ? 'Проверяем отмену…' : 'Получаем статус…';
  try {
    const path = '/api/v1/jobs/' + encodeURIComponent(id);
    if (cancel) await request(path + '/cancel', { method: 'POST' });
    const job = await (await request(path)).json();
    if (revision !== cardRevision) return;
    jobStatus.textContent = states[job.state] ?? job.state;
    cancelJob.hidden = !(job.operation === 'images.generate' && job.origin === 'http' && job.state === 'pending');
    if (job.result_url) {
      jobResult.hidden = false;
      jobResult.onclick = async () => {
        await navigate('library');
        const work = document.getElementById('work-' + job.result_url.split('/').at(-1));
        if (work) {
          work.scrollIntoView({block: 'center'});
          work.querySelector('button')?.focus({preventScroll: true});
        }
      };
    }
  } catch (error) {
    if (revision === cardRevision) jobStatus.textContent = error.message;
  } finally {
    if (revision === cardRevision) reloadJob.disabled = false;
  }
}

function appendOperatorReply(container, current) {
  const form = document.createElement('form');
  form.className = 'operator-support card';
  const ticket = document.createElement('select');
  const ticketHistory = document.createElement('ul');
  const body = document.createElement('textarea');
  const send = document.createElement('button');
  const notice = document.createElement('p');
  ticket.setAttribute('aria-label', 'Обращение');
  ticket.required = true;
  body.setAttribute('aria-label', 'Ответ оператора');
  body.placeholder = 'Ответ оператора';
  body.maxLength = 2000;
  body.required = true;
  send.type = 'submit';
  send.disabled = true;
  send.textContent = 'Сохранить ответ';
  notice.setAttribute('role', 'status');
  let historyRevision = 0;
  async function loadTicket() {
    const revision = ++historyRevision;
    send.disabled = true;
    ticketHistory.replaceChildren();
    if (!ticket.value) return;
    const selection = ticket.value;
    const response = await request('/api/v1/admin/support?ticket_id=' + encodeURIComponent(selection));
    const data = await response.json();
    if (!current() || revision !== historyRevision) return;
    const selected = ticket.selectedOptions[0];
    selected.textContent = ticketLabel(data);
    for (const item of data.messages) {
      const row = document.createElement('li');
      row.textContent = (item.author === 'operator' ? 'Оператор: ' : 'Пользователь: ') + item.body;
      ticketHistory.append(row);
    }
    send.disabled = false;
  }
  function ticketLabel(item) {
    return (item.status === 'answered' ? 'Есть ответ' : 'Открыто') + ' · ' +
      new Date(item.created_at).toLocaleString('ru-RU') + ' · ' + item.id;
  }
  const refreshHistory = async () => {
    const loading = loadTicket();
    const revision = historyRevision;
    try {
      await loading;
    } catch (error) {
      if (!current() || revision !== historyRevision) return;
      if (error.status === 401 || error.status === 403) void showAdministration();
      else notice.textContent = 'Не удалось открыть обращение. ' + error.message;
    }
  };
  ticket.onchange = refreshHistory;
  void (async () => {
    const response = await request('/api/v1/admin/support');
    const inbox = await response.json();
    if (!current()) return;
    for (const item of inbox.tickets) {
      const option = document.createElement('option');
      option.value = item.id;
      option.textContent = ticketLabel(item);
      ticket.append(option);
    }
    if (!inbox.tickets.length) notice.textContent = 'Обращений пока нет.';
    else refreshHistory();
  })().catch(error => {
    if (current()) notice.textContent = 'Не удалось загрузить обращения. ' + error.message;
  });
  let pending;
  form.onsubmit = async event => {
    event.preventDefault();
    if (!current() || send.disabled) return;
    const ticketId = ticket.value.trim();
    const text = body.value.trim();
    if (!ticketId || !text) return;
    if (!pending || pending.ticket_id !== ticketId || pending.text !== text) {
      pending = {ticket_id: ticketId, text, request_id: crypto.randomUUID()};
    }
    send.disabled = true;
    ticket.disabled = true;
    body.disabled = true;
    notice.textContent = 'Сохраняем ответ…';
    try {
      await request('/api/v1/admin/support/reply', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(pending),
      });
      if (!current()) return;
      body.value = '';
      pending = null;
      notice.textContent = 'Ответ сохранён. Владелец увидит его в истории обращения.';
      await loadTicket();
    } catch (error) {
      if (!current()) return;
      if (error.status === 401 || error.status === 403) {
        void showAdministration();
        return;
      }
      if (pending) {
        notice.textContent = 'Ответ не подтверждён. ' + error.message;
        send.disabled = false;
      } else {
        notice.textContent = 'Ответ сохранён. Не удалось обновить историю. ' + error.message;
      }
    } finally {
      ticket.disabled = false;
      body.disabled = false;
    }
  };
  form.append(ticket, ticketHistory, body, send, notice);
  container.append(form);
}

async function refreshCatalogue() {
  const session = token;
  const catalogue = await (await request('/api/v1/catalogue')).json();
  if (session === token) renderCatalogue(catalogue);
}

function appendModelVisibility(container, current) {
  const path = '/api/v1/admin/model-visibility';
  const form = document.createElement('form');
  const title = document.createElement('h3');
  const selection = document.createElement('select');
  const notice = document.createElement('p');
  const preview = document.createElement('button');
  const rollback = document.createElement('button');
  const confirm = document.createElement('button');
  title.textContent = 'Видимость моделей';
  selection.setAttribute('aria-label', 'Модель');
  notice.setAttribute('role', 'status');
  preview.type = rollback.type = confirm.type = 'button';
  rollback.textContent = 'Предпросмотр отката';
  confirm.textContent = 'Подтвердить видимость';
  let models = [];
  let pending;

  const selected = () => models[Number(selection.value)];
  const display = value => value === 'VISIBLE' ? 'Видима' : 'Скрыта';
  const render = () => {
    const model = selected();
    preview.textContent = model?.visibility === 'VISIBLE' ? 'Предпросмотр скрытия' : 'Предпросмотр показа';
    preview.disabled = !model;
    rollback.disabled = !model?.previous_visibility;
    confirm.hidden = !pending;
  };
  const send = async (action, body) => (await request(path + '/' + action, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
  })).json();
  async function load() {
    const response = await request(path);
    const data = await response.json();
    if (!current()) return;
    const index = selection.selectedIndex;
    models = data.models;
    selection.replaceChildren();
    models.forEach((model, position) => {
      const option = document.createElement('option');
      option.value = String(position);
      option.textContent = model.title + ' · ' + model.provider + ' · ' + model.operation +
        ' · ' + display(model.visibility);
      selection.append(option);
    });
    if (index >= 0 && index < models.length) selection.selectedIndex = index;
    if (!models.length) notice.textContent = 'Моделей пока нет.';
    render();
  }
  selection.onchange = () => {
    pending = null;
    notice.textContent = '';
    render();
  };
  async function action(run) {
    if (!current() || selection.disabled) return;
    selection.disabled = preview.disabled = rollback.disabled = confirm.disabled = true;
    try {
      await run();
    } catch (error) {
      if (!current()) return;
      if (error.status === 409) {
        pending = null;
        notice.textContent = 'Настройка изменилась. Запросите новый предпросмотр.';
        await load().catch(() => {});
      } else {
        if ([400, 401, 403, 404].includes(error.status)) pending = null;
        notice.textContent = error.message;
      }
    } finally {
      selection.disabled = confirm.disabled = false;
      render();
    }
  }
  function prepare(restore) {
    const model = selected();
    if (!model) return;
    pending = null;
    const visibility = restore ? model.previous_visibility : (model.visibility === 'VISIBLE' ? 'HIDDEN' : 'VISIBLE');
    const keys = {provider: model.provider, model_id: model.model_id, operation: model.operation, visibility};
    if (restore) keys.rollback_of = model.version;
    return action(async () => {
      notice.textContent = 'Проверяем настройку…';
      const result = await send('preview', keys);
      if (!current()) return;
      pending = {...keys, expected_version: result.version, request_id: crypto.randomUUID()};
      notice.textContent = result.title + ' · ' + display(result.visibility) + ' → ' +
        display(result.desired_visibility);
    });
  }
  preview.onclick = () => { void prepare(false); };
  rollback.onclick = () => { void prepare(true); };
  confirm.onclick = () => {
    if (!pending) return;
    void action(async () => {
      const result = await send('confirm', pending);
      pending = null;
      if (current()) {
        notice.textContent = result.title + ' · ' + display(result.visibility) + '. Изменение сохранено.';
      }
      await Promise.all([current() && load(), refreshCatalogue()]);
    });
  };
  form.onsubmit = event => event.preventDefault();
  form.append(title, selection, preview, rollback, confirm, notice);
  container.append(form);
  render();
  void load().catch(error => {
    if (current()) notice.textContent = error.message;
  });
}

function appendFixtureTariff(container, current) {
  const path = '/api/v1/admin/flux-tariff';
  const panel = document.createElement('section');
  panel.className = 'fixture-tariff';
  const title = document.createElement('h2');
  title.textContent = 'Тестовый тариф FLUX Schnell';
  const summary = document.createElement('p');
  const audit = document.createElement('p');
  const notice = document.createElement('p');
  notice.setAttribute('role', 'status');
  const preview = document.createElement('button');
  const approve = document.createElement('button');
  const cancel = document.createElement('button');
  cancel.textContent = 'Отменить предпросмотр';
  panel.append(title, summary, audit, preview, approve, cancel, notice);
  container.append(panel);

  let state;
  let pending;
  let busy = false;
  const send = async (suffix, value) => (await request(path + '/' + suffix, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(value),
  })).json();
  const render = () => {
    const rollback = state?.amount === 3;
    preview.textContent = rollback ? 'Предпросмотр отката' : 'Предпросмотр публикации';
    approve.textContent = rollback ? 'Подтвердить откат' : 'Подтвердить публикацию';
    preview.disabled = busy || !state;
    preview.hidden = Boolean(pending);
    approve.hidden = cancel.hidden = !pending;
    approve.disabled = cancel.disabled = busy;
  };
  function display(value) {
    state = value;
    summary.textContent = 'images.generate · n=1 · ' + value.amount + ' токена за запрос · версия ' + value.version;
    if (value.audit) {
      const event = value.audit;
      audit.textContent = 'Аудит · версия ' + event.version + ' · ' + event.previous_amount + ' → ' +
        event.amount + ' · оператор ' + event.actor_id + ' · ' + new Date(event.recorded_at).toLocaleString('ru-RU') +
        (event.rollback_of ? ' · откат версии ' + event.rollback_of : '');
    } else {
      audit.textContent = 'Публикаций пока нет.';
    }
  }
  async function load() {
    const value = await (await request(path)).json();
    if (current()) display(value);
  }
  async function action(run) {
    if (!current() || busy) return;
    busy = true;
    render();
    try {
      await run();
    } catch (error) {
      if (!current()) return;
      if (error.status === 409) {
        state = pending = null;
        notice.textContent = 'Версия или состояние тарифа изменились. Откройте новый предпросмотр.';
        await load().catch(() => {});
      } else if (error.status === 401 || error.status === 403) {
        state = pending = null;
        summary.textContent = audit.textContent = '';
        notice.textContent = 'Тестовый тариф доступен только владельцу стенда.';
      } else {
        notice.textContent = error.message;
      }
    } finally {
      busy = false;
      render();
    }
  }
  preview.onclick = () => {
    void action(async () => {
      const value = state.amount === 2 ? {amount: 3} : {amount: 2, rollback_of: state.version};
      const draft = await send('preview', value);
      if (!current()) return;
      pending = {...value, expected_version: draft.version, request_id: crypto.randomUUID()};
      notice.textContent = 'Предпросмотр. Базовая цена ' + draft.amount + ' → ' + draft.desired_amount +
        ' токена за запрос. Итог с действующей наценкой ' + draft.sale_amount + ' → ' +
        draft.desired_sale_amount + ' токена за запрос.';
    });
  };
  approve.onclick = () => {
    void action(async () => {
      const result = await send('confirm', pending);
      if (!current()) return;
      notice.textContent = pending.rollback_of ? 'Тариф восстановлен.' : 'Тариф опубликован.';
      pending = null;
      display(result);
    });
  };
  cancel.onclick = () => {
    pending = null;
    notice.textContent = '';
    render();
  };
  render();
  void action(async () => {
    try {
      await load();
    } catch (error) {
      if (current() && error.status === 403) panel.remove();
      else throw error;
    }
  });
}

let adminRequest = 0;
const operationsFields = {
  registered_users: 'Пользователи',
  legacy_queued_jobs: 'Задания в старой очереди',
  quoted_pending_tasks: 'Задания с расчётом, ожидающие запуска',
  legacy_running_or_uncertain: 'Запущенные или неопределённые задания в старой очереди',
  quoted_running_or_uncertain: 'Запущенные или неопределённые задания с расчётом',
  live_reserved_tokens: 'Токены в резерве',
  live_payment_debt_tokens: 'Платёжный долг, токены',
  referral_debt_tokens: 'Реферальный долг, токены',
  referral_payment_review_cases: 'Реферальные платежи на сверке',
};
const operationsSections = [
  ['tasks_by_period_and_status', 'Задания по дням', {local_day: 'Дата', source: 'Очередь', status: 'Статус', task_count: 'Заданий'}],
  ['tasks_by_provider_and_model', 'Провайдеры и модели', {provider: 'Провайдер', model_id: 'Модель', source: 'Очередь', task_count: 'Заданий'}],
  ['provider_job_statuses', 'Статусы заданий у провайдеров', {provider: 'Провайдер', model_id: 'Модель', kind: 'Тип', status: 'Статус', task_count: 'Заданий'}],
  ['wallet_movements', 'Движения кошелька', {local_day: 'Дата', mode: 'Режим', kind: 'Тип', operation_count: 'Операций',
    available_delta: 'Изменение баланса, токены', reserved_delta: 'Изменение резерва, токены'}],
  ['payments', 'Платежи', {local_day: 'Дата', provider: 'Провайдер', currency: 'Валюта', status: 'Статус',
    payment_count: 'Платежей', order_amount: 'Сумма'}],
  ['reconciliation_queue', 'Очередь сверки', {source: 'Источник', provider: 'Провайдер', operation: 'Операция', status: 'Статус', case_count: 'Случаев'}],
  ['provider_cost_evidence', 'Подтверждённая себестоимость', {provider: 'Провайдер', unit: 'Единица', known_count: 'Подтверждено',
    unknown_count: 'Неизвестно', confirmed_unbilled_count: 'Без списания', amount: 'Сумма'}],
];

function appendOperationsReport(report, data) {
  const snapshot = document.createElement('ul');
  for (const [key, label] of Object.entries(operationsFields)) {
    snapshot.append(listItem(label + ': ' + data.current_state[key]));
  }
  const health = document.createElement('p');
  health.textContent = 'Текущая доступность провайдеров: ' +
    (data.current_state.provider_health === 'NOT_PROVEN' ? 'не проверена' : data.current_state.provider_health);
  const cost = document.createElement('p');
  const coverage = data.provider_cost_coverage;
  cost.textContent = 'Без подтверждения стоимости или списания: ' +
    coverage.without_cost_or_bill_evidence + ' из ' + coverage.accepted_task_count + ' принятых заданий.';
  const alerts = document.createElement('p');
  const queue = data.reconciliation_queue;
  const cases = queue.groups.reduce((sum, item) => sum + item.case_count, 0);
  alerts.textContent = 'Случаев на сверке за период: ' + (queue.truncated ? 'не менее ' : '') + cases + '.';
  report.append(snapshot, health, cost, alerts);

  for (const [key, label, columns] of operationsSections) {
    const section = data[key];
    const details = document.createElement('details');
    const title = document.createElement('summary');
    title.textContent = label;
    details.append(title);
    const rows = document.createElement('ul');
    rows.className = 'cards';
    for (const row of section.groups) {
      rows.append(listItem(Object.entries(columns).map(([field, caption]) =>
        caption + ': ' + (row[field] ?? '—')).join(' · ')));
    }
    if (!section.groups.length) rows.append(listItem('Нет данных за период.'));
    if (section.truncated) rows.append(listItem('Показано групп: ' + section.groups.length + ' из ' + section.group_count + '.'));
    details.append(rows);
    report.append(details);
  }
}

const operatorSections = {
  users: 'Пользователи', jobs: 'Задания', queue: 'Очередь', models: 'Модели',
  providers: 'Провайдеры', payments: 'Платежи', wallets: 'Кошельки',
  reconciliation: 'Финансовая сверка', incidents: 'Инциденты',
};
const operatorFields = {
  id: 'Идентификатор', user_id: 'Аккаунт', job_id: 'Задание', model_id: 'Модель',
  title: 'Название', blocked: 'Заблокирован', status: 'Статус', operation: 'Операция',
  provider: 'Провайдер', created_at: 'Создано', completed_at: 'Завершено', next_check: 'Следующая проверка',
  settlement: 'Расчёт по заданию', overdue: 'Просрочено', visibility: 'Видимость',
  visibility_version: 'Версия видимости', catalogue_adapter: 'Адаптер каталога',
  execution_adapter: 'Адаптер запуска', manifest_status: 'Манифест', health: 'Доступность',
  currency: 'Валюта', amount: 'Сумма в минимальных единицах', credits: 'Токены',
  topup_state: 'Состояние пополнения', returned_minor: 'Возвращено в минимальных единицах',
  returned_tokens: 'Возвращено токенов', referral_review: 'Реферальная сверка',
  mode: 'Режим', available: 'Доступно', reserved: 'В резерве', payment_debt: 'Платёжный долг',
  referral_debt: 'Реферальный долг', kind: 'Тип', check: 'Проверка', components: 'Состав обязательств',
  capture_id: 'Списание', payment_id: 'Платёж', ledger_id: 'Запись ledger', reason: 'Причина',
  actual: 'Фактически', expected: 'Ожидалось', unsettled_jobs: 'Задания', refunding_payments: 'Возвраты',
  task_ledger: 'Резервы заданий', affected_funding: 'Возможное связанное финансирование',
  payment_state: 'Состояние платежа', affected_funding_basis: 'Основание оценки',
  eligible_paid_total: 'Допустимое PAID финансирование', original_reward: 'Исходная награда',
  recorded_reversal: 'Подтверждённое сторно', unresolved_reward_amount_status: 'Статус оставшейся суммы',
};

function appendOperatorObjects(container, current) {
  const panel = document.createElement('section');
  const title = document.createElement('h2');
  title.textContent = 'Операторские разделы';
  const sections = document.createElement('select');
  sections.setAttribute('aria-label', 'Операторский раздел');
  for (const [value, label] of Object.entries(operatorSections)) {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = label;
    sections.append(option);
  }
  const items = document.createElement('ul');
  items.className = 'cards';
  const detail = document.createElement('ul');
  detail.className = 'cards';
  detail.setAttribute('aria-label', 'Сведения об объекте');
  const notice = document.createElement('p');
  notice.setAttribute('role', 'status');
  const previous = document.createElement('button');
  previous.textContent = 'Предыдущая страница';
  const next = document.createElement('button');
  next.textContent = 'Следующая страница';
  previous.disabled = next.disabled = true;
  panel.append(title, sections, notice, items, previous, next, detail);
  container.append(panel);

  const pageSize = 10;
  let offset = 0;
  let generation = 0;
  const path = section => '/api/v1/admin/objects/' + encodeURIComponent(section);
  const valueText = value => {
    if (value === 'NOT_PROVEN') return 'Не подтверждено';
    if (typeof value === 'boolean') return value ? 'Да' : 'Нет';
    if (value && typeof value === 'object') return Object.entries(value).map(([key, value]) =>
      (operatorFields[key] ?? key) + ': ' + valueText(value)).join(' · ');
    return value ?? '—';
  };
  function displayError(error) {
    if (error.status === 401 || error.status === 403) {
      items.replaceChildren();
      detail.replaceChildren();
      previous.disabled = next.disabled = true;
      notice.textContent = 'Доступ к операторским разделам закрыт.';
    } else {
      notice.textContent = error.status === 404 ? 'Объект больше недоступен.' : 'Не удалось загрузить данные.';
    }
  }
  async function selectObject(section, id) {
    const revision = ++generation;
    detail.replaceChildren();
    notice.textContent = 'Загружаем сведения…';
    try {
      const response = await request(path(section) + '?' + new URLSearchParams({id}));
      const entry = await response.json();
      if (!current() || revision !== generation) return;
      const fields = Object.entries(entry).filter(([key, value]) => key in operatorFields && value !== null);
      detail.replaceChildren(...fields.map(([key, value]) => listItem(operatorFields[key] + ': ' + valueText(value))));
      notice.textContent = 'Сведения загружены.';
    } catch (error) {
      if (current() && revision === generation) displayError(error);
    }
  }
  async function load() {
    const revision = ++generation;
    const section = sections.value || 'users';
    detail.replaceChildren();
    items.replaceChildren();
    previous.disabled = next.disabled = true;
    notice.textContent = 'Загрузка…';
    try {
      const response = await request(path(section) + '?' + new URLSearchParams({limit: pageSize, offset}));
      const data = await response.json();
      if (!current() || revision !== generation) return;
      for (const object of data.items) {
        const item = document.createElement('li');
        const choose = document.createElement('button');
        const label = object.title ?? object.model_id ?? object.reason ?? object.check ?? object.kind ??
          object.provider ?? object.user_id?.slice(0, 8) ?? object.id.slice(0, 8);
        const state = object.status ?? object.visibility ?? object.mode;
        choose.textContent = label + (state ? ' · ' + state : '');
        choose.onclick = () => { void selectObject(section, object.id); };
        item.append(choose);
        items.append(item);
      }
      notice.textContent = data.truncated ? 'Показаны первые случаи каждой проверки.' :
        (data.items.length ? '' : 'Записей пока нет.');
      previous.disabled = offset === 0;
      next.disabled = !data.has_more;
    } catch (error) {
      if (current() && revision === generation) {
        previous.disabled = offset === 0;
        displayError(error);
      }
    }
  }
  sections.onchange = () => { offset = 0; void load(); };
  previous.onclick = () => { offset = Math.max(0, offset - pageSize); void load(); };
  next.onclick = () => { offset += pageSize; void load(); };
  void load();
}

async function showAdministration() {
  if (!token) return;
  const id = ++adminRequest;
  const session = token;
  const current = () => id === adminRequest && token === session && activePanel === 'administration';
  const notice = document.querySelector('#admin-status');
  const report = document.querySelector('#admin-report');
  report.replaceChildren();
  notice.textContent = 'Проверяем полномочия…';
  let canReply = false;
  let canSetVisibility = false;
  let canReadOperations = false;
  let canPublishFixture = false;
  try {
    const auth = await request('/api/v1/admin/capabilities');
    const authority = await auth.json();
    if (!current()) return;
    canReply = authority.capabilities.includes('support.operate');
    if (canReply) appendOperatorReply(report, current);
    canSetVisibility = authority.capabilities.includes('settings.visibility');
    if (canSetVisibility) appendModelVisibility(report, current);
    canPublishFixture = authority.capabilities.includes('pricing.publish_fixture');
    if (canPublishFixture) appendFixtureTariff(report, current);
    canReadOperations = authority.capabilities.includes('operations.read');
    if (!canReadOperations) {
      notice.textContent = canSetVisibility ? 'Настройки каталога' : canReply ? 'Поддержка' : 'Нет доступа к административному обзору.';
      return;
    }
    appendOperatorObjects(report, current);
    notice.textContent = 'Загружаем обзор за 7 дней…';
    const end = new Date();
    const start = new Date(end.getTime() - 7 * 86400000);
    const query = new URLSearchParams({start: start.toISOString(), end: end.toISOString(), limit: '30'});
    const response = await request('/api/v1/admin/operations?' + query);
    const data = await response.json();
    if (!current()) return;
    appendOperationsReport(report, data);
    notice.textContent = 'Обзор за 7 дней · ' + authority.role;
  } catch (error) {
    if (!current()) return;
    if ((!canReply && !canSetVisibility && !canReadOperations && !canPublishFixture) || error.status === 401 || error.status === 403) {
      report.replaceChildren();
    }
    notice.textContent = 'Обзор недоступен. ' + error.message;
  }
}

document.querySelector('#admin-reload').onclick = () => { void showAdministration(); };

const ownerSupportStatus = document.querySelector('#support-status');
const ownerSupportDraft = document.querySelector('#owner-support-text');
const ownerSupportList = document.querySelector('#owner-support-list');
const ownerSupportHistory = document.querySelector('#owner-support-history');
let ownerSupportRevision = 0;
let pendingSupport;

async function showSupport(ticket) {
  const revision = ++ownerSupportRevision;
  const session = token;
  const current = () => revision === ownerSupportRevision && token === session && activePanel === 'support';
  ownerSupportStatus.textContent = 'Загрузка…';
  ownerSupportHistory.replaceChildren();
  try {
    const path = '/api/v1/support' + (ticket ? '?ticket_id=' + encodeURIComponent(ticket) : '');
    const data = await (await request(path)).json();
    if (!current()) return;
    if (ticket) {
      ownerSupportHistory.replaceChildren(...data.messages.map(message =>
        listItem((message.author === 'operator' ? 'Поддержка: ' : 'Вы: ') + message.body)));
      if (data.has_more) ownerSupportHistory.append(listItem('Показаны первые сообщения.'));
    } else {
      ownerSupportList.replaceChildren(...data.tickets.map(entry => {
        const row = document.createElement('li');
        const open = document.createElement('button');
        open.textContent = new Date(entry.created_at).toLocaleString('ru-RU') +
          (entry.status === 'answered' ? ' · Есть ответ' : ' · Ожидает ответа');
        open.onclick = () => { void showSupport(entry.id); };
        row.append(open);
        return row;
      }));
      if (data.has_more) ownerSupportList.append(listItem('Показаны последние обращения.'));
    }
    ownerSupportStatus.textContent = ticket || data.tickets.length ? '' : 'Обращений пока нет.';
  } catch (error) {
    if (current()) ownerSupportStatus.textContent = error.message;
  }
}

document.querySelector('#owner-support-refresh').onclick = () => { if (token) void showSupport(); };
const ownerSupportCreate = document.querySelector('#owner-support-create');
ownerSupportCreate.onclick = async () => {
  if (!token || ownerSupportCreate.disabled) return;
  const text = ownerSupportDraft.value.trim();
  if (!text) {
    ownerSupportStatus.textContent = 'Введите текст обращения.';
    return;
  }
  ownerSupportCreate.disabled = true;
  ownerSupportDraft.disabled = true;
  const session = token;
  try {
    if (pendingSupport?.text !== text || pendingSupport.session !== session) {
      pendingSupport = {text, session, id: crypto.randomUUID()};
    }
    await request('/api/v1/support', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({text, request_id: pendingSupport.id}),
    });
    pendingSupport = null;
    if (token !== session) return;
    ownerSupportDraft.value = '';
    if (activePanel === 'support') await showSupport();
  } catch (error) {
    if (token === session && activePanel === 'support') ownerSupportStatus.textContent = error.message;
  } finally {
    ownerSupportCreate.disabled = !!accessFailure;
    ownerSupportDraft.disabled = !!accessFailure;
  }
};

function navigate(panel) {
  r106Revision++;
  clearR106Media();
  cardRevision++;
  if (panel !== 'library') closePreview();
  history.replaceState({ ...history.state, jobId: null }, '');
  overview.hidden = false;
  card.hidden = true;
  selectPanel(panel);
  if (panel === 'home' && token) window.R124UserSections?.loadHomeRecent?.();
  if (panel === 'support' && token) { if (window.R122SupportUser) window.R122SupportUser.load(); else void showSupport(); }
  if (panel === 'profile' && token) void showProfile();
  if (panel === 'account' && token) {
    window.R124UserSections?.loadAccount?.();
    void ensureR119TopupForAccount();
  }
  if (panel === 'history' && token) window.R124UserSections?.loadHistory?.({ preserveState: false });
  if (panel === 'information') window.R124UserSections?.renderInformation?.();
  if (panel === 'help') window.R124UserSections?.loadHelp?.();
  if (panel === 'referral' && token) { if (window.R118ReferralsUser) window.R118ReferralsUser.load(); else void showReferral(); }
  if (panel === 'studio' && token) {
    window.R117StudiosUser?.init?.({
      request,
      getToken: () => token,
      onAuthFailure: clearAccess,
      navigate,
      selectPanel,
      refreshWallet: () => showBalance().catch(() => {}),
    });
    window.R117StudiosUser?.renderStudiosHub?.();
  }
  if (panel === 'work-library' && token) {
    window.R117StudiosUser?.openLibrary?.({ preserveState: true });
  }
  if (panel === 'administration' && token) void showAdministration();
  if (panel === 'balance' && token) showBalance().catch(showError);
  if (panel === 'library' && token) return Promise.all([showJobs(), showWorks(0)]).catch(showError);
}

for (const tab of [...tabs, ...document.querySelectorAll('[data-nav-panel]')]) {
  tab.onclick = () => navigate(tab.dataset?.panel || tab.dataset?.navPanel);
}

if (typeof document.addEventListener === 'function') {
  document.addEventListener('click', event => {
    const target = event.target;
    if (!target || typeof target.closest !== 'function') return;
    const backBtn = target.closest('.fb-back-btn');
    if (backBtn && !backBtn.disabled) {
      shellBack();
      return;
    }
    const navBtn = target.closest('[data-panel], [data-nav-panel]');
    const navTarget = navBtn?.dataset?.panel || navBtn?.dataset?.navPanel;
    if (navBtn && typeof navBtn.onclick !== 'function' && !navBtn.disabled && navTarget) {
      navigate(navTarget);
    }
  });
}
cancelJob.onclick = () => openJob(history.state.jobId, true);
reloadJob.onclick = () => openJob(history.state.jobId);
document.querySelector('#back-to-works').onclick = () => navigate('library');

document.querySelector('#previous').onclick = () => showWorks(page - 1).catch(showError);
document.querySelector('#next').onclick = () => showWorks(page + 1).catch(showError);
const retryStartup = document.querySelector('#retry-startup');
retryStartup.onclick = () => location.reload();
consentAccept.onclick = async () => {
  if (!presentedTerms || consentAccept.disabled || !document.querySelector('#consent-terms-read').checked || !document.querySelector('#consent-privacy-read').checked) return;
  consentAccept.disabled = true;
  try {
    if (token) await request('/api/v1/consents',{method:'POST',headers:{'Content-Type':'application/json','X-Request-ID':crypto.randomUUID()},body:JSON.stringify({documents:presentedTerms.documents.map(({kind,version_id,hash})=>({kind,version_id,hash}))})});
    await start(presentedTerms);
  } catch (error) {
    showError(error);
  } finally {
    consentAccept.disabled = !document.querySelector('#consent-terms-read').checked || !document.querySelector('#consent-privacy-read').checked;
  }
};
window.__r122UserHost = { getToken: () => token, isAuthenticated: () => Boolean(token && !accessFailure), getActivePanel: () => activePanel, clearAccess, offerConsent };
window.R117StudiosUser?.init?.({
  request,
  getToken: () => token,
  onAuthFailure: clearAccess,
  navigate,
  selectPanel,
  refreshWallet: () => showBalance().catch(() => {}),
});
window.R124UserSections?.init?.({
  request,
  getToken: () => token,
  isAuthenticated: () => Boolean(token && !accessFailure),
  navigate,
  selectPanel,
  offerConsent,
  clearAccess,
  applyTheme: t => { wantedTheme = t; applyTheme(t); return saveTheme(); },
  getTheme: () => document?.documentElement?.dataset?.theme || 'dark',
  showError,
  refreshTopup: ensureR119TopupForAccount,
});
start().catch(error => {
  showError(error);
  // Reload resumes the signed-in session and fetches the screens again.
  retryStartup.hidden = !(token && (error.networkError || error.status >= 500));
});
