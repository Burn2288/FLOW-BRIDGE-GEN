/* R1-23: Admin Notification Routes (A83) & Delivery History / Evidence-Based Reconcile (A84). */
'use strict';
(() => {
  const SECRET_KEY_RE = /^(secret|secret_value|api_key|access_token|refresh_token|token|password|_private|authorization|credentials|init_data|initData|launch_url|webhook_body|raw_payload)$/i;
  const INT64_MIN = -9223372036854775808n;
  const INT32_MAX = 2147483647n;
  const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

  const GENERATION_FAMILIES = new Set([
    'generation.succeeded',
    'generation.failed',
    'generation.uncertain',
  ]);

  const EVENT_FAMILIES = [
    { value: '__default__', label: 'Маршрут по умолчанию (__default__)', needsKind: false },
    { value: 'finance.topup.credited', label: 'Пополнение баланса (Top-up · finance.topup.credited)', needsKind: false },
    { value: 'payment.failed', label: 'Ошибка платежа (payment.failed)', needsKind: false },
    { value: 'payment.reconciliation_required', label: 'Требуется сверка платежа (payment.reconciliation_required)', needsKind: false },
    { value: 'generation.succeeded', label: 'Генерация завершена (generation.succeeded)', needsKind: true },
    { value: 'generation.failed', label: 'Ошибка генерации (generation.failed)', needsKind: true },
    { value: 'generation.uncertain', label: 'Неизвестный исход генерации (generation.uncertain)', needsKind: true },
    { value: 'support.ticket_created', label: 'Новое обращение (Report · support.ticket_created)', needsKind: false },
  ];

  const KIND_OPTIONS = [
    { value: 'image', label: 'Фото (image)' },
    { value: 'video', label: 'Видео (video)' },
    { value: 'audio', label: 'Озвучка текста (audio)' },
    { value: 'music', label: 'Музыка (music)' },
  ];

  const FAMILY_LABEL_MAP = Object.fromEntries(EVENT_FAMILIES.map(item => [item.value, item.label]));
  const KIND_LABEL_MAP = Object.fromEntries(KIND_OPTIONS.map(item => [item.value, item.label]));

  const DELIVERY_STATE_LABELS = {
    pending: 'Ожидает отправки (pending)',
    claimed: 'Взято в обработку (claimed)',
    sending: 'Выполняется отправка (sending)',
    sent: 'Отправлено (sent)',
    retry_wait: 'Ожидает безопасного повтора (retry_wait)',
    unavailable: 'Цель недоступна (unavailable)',
    failed: 'Завершено с ошибкой (failed)',
    unknown: 'Неизвестный исход — требуется сверка (unknown)',
    suppressed: 'Подавлено политикой маршрута (suppressed)',
  };

  let customHost = null;
  let customRoutesContainer = null;
  let customDeliveriesContainer = null;

  let routesBuilt = false;
  let deliveriesBuilt = false;
  let sharedSingleSectionMode = false;
  let activeSubView = 'routes';

  let routesSeq = 0;
  let deliveriesSeq = 0;

  let currentRevision = null;
  let configuredStatus = null;
  let routeRows = [];
  let localCheckPassed = false;
  let saveOp = null;
  let testOp = null;

  let deliveriesCursor = null;
  let deliveriesNextCursor = null;
  const deliveriesCursorHistory = [];
  let deliveriesItems = [];
  let expandedDeliveryId = null;
  const reconcileOps = new Map();

  const host = () => customHost || window.__r114AdminHost;
  const el = id => document.getElementById(id);

  function node(tag, text, className) {
    const n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (className) n.className = className;
    return n;
  }

  function redactSecrets(value) {
    if (value === null || value === undefined || typeof value !== 'object') return value;
    if (Array.isArray(value)) return value.map(redactSecrets);
    const out = {};
    for (const [k, v] of Object.entries(value)) {
      if (SECRET_KEY_RE.test(k)) continue;
      out[k] = redactSecrets(v);
    }
    return out;
  }

  function setStatus(id, message, isError = false) {
    const target = el(id);
    if (!target) return;
    target.textContent = message;
    target.dataset.error = isError ? 'true' : 'false';
  }

  function isAuthenticated() {
    const h = host();
    if (!h) return false;
    return typeof h.isAuthenticated === 'function' ? h.isAuthenticated() : true;
  }

  async function apiRequest(path, options = {}) {
    const h = host();
    if (!h) throw Error('Административный host не инициализирован.');
    if (typeof h.adminRequest === 'function') {
      return h.adminRequest(path, options);
    }
    const res = await h.request(path, options);
    return res?.data ?? res;
  }

  async function runMutation(fn) {
    const h = host();
    if (!isAuthenticated()) return;
    if (typeof h?.isMutationPending === 'function' && h.isMutationPending()) return;
    h?.setMutationPending?.(true);
    try {
      await fn();
    } finally {
      h?.setMutationPending?.(false);
    }
  }

  function opKey(slot, payload) {
    const serialized = JSON.stringify(payload);
    if (slot && slot.payload === serialized) return slot;
    return { payload: serialized, key: crypto.randomUUID() };
  }

  function formatError(error) {
    const code = error?.code ? ` · ${error.code}` : '';
    if (error?.code === 'TEST_TARGET_DENIED') {
      return `Тестовая цель не разрешена владельцем (403${code}). Разрешение задаётся в notification_approved_test_targets.`;
    }
    if (error?.code === 'STALE_REVISION' || error?.code === 'REVISION_CONFLICT') {
      return `Ревизия устарела (409${code}). Обновите данные с сервера и повторите проверку.`;
    }
    if (error?.code === 'IDEMPOTENCY_CONFLICT') {
      return `Конфликт ключа идемпотентности (409${code}). Изменённый запрос требует нового подтверждения.`;
    }
    if (error?.code === 'DELIVERY_UNKNOWN') {
      return `Доставка уже вышла из состояния unknown (409${code}). Обновите историю доставки.`;
    }
    if (error?.code === 'INVALID_GROUP_OR_TOPIC') {
      return `Некорректный ID группы или темы (422${code}). Проверьте отрицательный int64 ID группы и положительный ID темы.`;
    }
    if (error?.code === 'INVALID_EVENT_SELECTOR') {
      return `Некорректный selector события или категории студии (422${code}).`;
    }
    if (error?.status === 409) {
      return `Конфликт ревизий или состояния (409${code}). Обновите данные и проверьте изменение заново.`;
    }
    if (error?.status === 422) {
      return `Ошибка проверки данных сервером (422${code}). Проверьте корректность заполненных полей.`;
    }
    if (error?.status === 404) {
      return `Запись не найдена (404${code}).`;
    }
    if (error?.status === 429) {
      return `Слишком много запросов (429${code}). Повторите позже.`;
    }
    if (error?.status === 503) {
      return `Сервис временно недоступен (503${code}). Введённые данные формы сохранены.`;
    }
    return `${error?.message || 'Операция не выполнена.'}${code}`;
  }

  function getRoutesContainer() {
    return customRoutesContainer || el('admin-notifications');
  }

  function getDeliveriesContainer() {
    if (customDeliveriesContainer) return customDeliveriesContainer;
    return el('admin-notification-deliveries') || getRoutesContainer();
  }

  function usesSeparateDeliveriesSection() {
    const r = getRoutesContainer();
    const d = getDeliveriesContainer();
    return Boolean(r && d && r !== d);
  }

  function selectorKey(family, kind) {
    return `${family || ''}::${kind || ''}`;
  }

  function selectorLabel(family, kind) {
    const famLabel = FAMILY_LABEL_MAP[family] || family || 'неизвестно';
    if (!kind) return famLabel;
    return `${famLabel} · ${KIND_LABEL_MAP[kind] || kind}`;
  }

  function parseDecimalGroupId(raw) {
    const text = String(raw ?? '').trim();
    if (!text) return { ok: true, empty: true, value: null };
    if (!/^-?\d{1,20}$/.test(text)) {
      return { ok: false, error: 'ID группы должен быть целым десятичным числом без пробелов.' };
    }
    let val;
    try {
      val = BigInt(text);
    } catch {
      return { ok: false, error: 'Некорректное целое число для ID группы.' };
    }
    if (val >= 0n) {
      return { ok: false, error: 'ID группы должен быть строго отрицательным (group_id < 0, не account ID).' };
    }
    if (val < INT64_MIN) {
      return { ok: false, error: 'ID группы выходит за пределы signed int64.' };
    }
    return { ok: true, empty: false, value: val.toString(10) };
  }

  function parseDecimalThreadId(raw) {
    const text = String(raw ?? '').trim();
    if (!text) return { ok: true, empty: true, value: null };
    if (!/^[1-9]\d{0,9}$/.test(text)) {
      return { ok: false, error: 'ID темы (thread_id) должен быть строго положительным целым числом (> 0).' };
    }
    let val;
    try {
      val = BigInt(text);
    } catch {
      return { ok: false, error: 'Некорректный ID темы.' };
    }
    if (val <= 0n || val > INT32_MAX) {
      return { ok: false, error: 'ID темы выходит за пределы int32 (1..2147483647).' };
    }
    return { ok: true, empty: false, value: Number(val) };
  }

  function normalizeRouteFromServer(item) {
    const family = String(item?.event_family ?? '__default__');
    const needsKind = GENERATION_FAMILIES.has(family);
    const kind = needsKind ? (item?.kind ? String(item.kind) : 'image') : null;
    const rawGroup = item?.group_id;
    const groupId = rawGroup === null || rawGroup === undefined || rawGroup === ''
      ? ''
      : String(rawGroup);
    const rawThread = item?.thread_id;
    const threadId = rawThread === null || rawThread === undefined || rawThread === '' || String(rawThread) === '0'
      ? ''
      : String(rawThread);
    return {
      event_family: family,
      kind,
      is_default: family === '__default__' || Boolean(item?.is_default),
      enabled: Boolean(item?.enabled),
      group_id: groupId,
      thread_id: threadId,
      state: item?.state ? String(item.state) : (item?.enabled ? 'published' : 'disabled'),
    };
  }

  function invalidateRoutesReview() {
    localCheckPassed = false;
    saveOp = null;
    if (el('r123-routes-confirm-check')) el('r123-routes-confirm-check').checked = false;
    if (el('r123-routes-save')) el('r123-routes-save').disabled = true;
    const box = el('r123-routes-check-summary');
    if (box) {
      box.hidden = true;
      box.replaceChildren();
    }
  }

  function syncRoutesSaveAvailability() {
    const check = el('r123-routes-confirm-check');
    const saveBtn = el('r123-routes-save');
    const reason = el('r123-routes-reason');
    if (!saveBtn) return;
    const hasReason = Boolean(reason && reason.value.trim().length >= 1 && reason.value.trim().length <= 200);
    saveBtn.disabled = !check?.checked || !hasReason || currentRevision === null;
  }

  function syncTestSendAvailability() {
    const famSel = el('r123-test-family');
    const kindField = el('r123-test-kind-field');
    const kindSel = el('r123-test-kind');
    const confirmCheck = el('r123-test-confirm-check');
    const sendBtn = el('r123-test-send-btn');
    if (famSel && kindField && kindSel) {
      const needsKind = GENERATION_FAMILIES.has(famSel.value);
      kindField.hidden = !needsKind;
      kindSel.disabled = !needsKind;
    }
    if (sendBtn) {
      sendBtn.disabled = !confirmCheck?.checked || currentRevision === null;
    }
  }

  function updateHeaderBadges() {
    const badge = el('r123-routes-badge');
    const revEl = el('r123-routes-revision');
    const testRev = el('r123-test-target-rev');
    if (badge) {
      if (currentRevision === null) {
        badge.textContent = 'Статус: не загружено';
      } else if (configuredStatus === 'configured_unverified') {
        badge.textContent = 'Статус: настроено · не проверено (configured_unverified)';
      } else if (configuredStatus) {
        badge.textContent = `Статус: ${configuredStatus}`;
      } else {
        badge.textContent = 'Статус: настроено · не проверено (configured / unverified)';
      }
    }
    if (revEl) {
      revEl.textContent = currentRevision === null ? 'Ревизия: —' : `Ревизия маршрутов: ${currentRevision}`;
    }
    if (testRev) {
      testRev.value = currentRevision === null ? '' : String(currentRevision);
    }
  }

  function renderRouteRows() {
    const list = el('r123-routes-list');
    if (!list) return;
    list.replaceChildren();

    if (!routeRows.length) {
      list.append(node('p', 'Маршруты не заданы (базовое состояние rev 0: все уведомления подавляются до настройки).', 'muted'));
      return;
    }

    routeRows.forEach((row, idx) => {
      const card = node('article', undefined, 'card r114-item-card');
      card.dataset.selector = selectorKey(row.event_family, row.kind);

      const title = node('h3', selectorLabel(row.event_family, row.kind));
      const meta = node(
        'p',
        row.event_family === '__default__'
          ? 'Базовый маршрут по умолчанию для всех разрешённых событий без явного override.'
          : 'Явный selector override (отключение подавляет событие без возврата к __default__).',
        'muted',
      );

      const enabledField = node('div', undefined, 'form-field');
      const enabledLabel = node('label');
      const enabledCheck = node('input');
      enabledCheck.type = 'checkbox';
      enabledCheck.checked = Boolean(row.enabled);
      enabledCheck.className = 'r123-route-enabled';
      enabledCheck.onchange = () => {
        row.enabled = enabledCheck.checked;
        invalidateRoutesReview();
      };
      enabledLabel.append(enabledCheck, document.createTextNode(' Маршрут включён (при снятии — явное отключение / suppressed)'));
      enabledField.append(enabledLabel);

      const grid = node('div', undefined, 'r114-field-grid');

      const groupField = node('div', undefined, 'form-field');
      const groupIdInputId = `r123-route-group-${idx}`;
      const groupLabel = node('label', 'ID группы Telegram (отрицательный int64)');
      groupLabel.htmlFor = groupIdInputId;
      const groupInput = node('input');
      groupInput.id = groupIdInputId;
      groupInput.type = 'text';
      groupInput.inputMode = 'numeric';
      groupInput.autocomplete = 'off';
      groupInput.placeholder = '-1001234567890123456';
      groupInput.maxLength = 20;
      groupInput.value = row.group_id;
      groupInput.className = 'r123-route-group';
      groupInput.oninput = () => {
        row.group_id = groupInput.value.trim();
        invalidateRoutesReview();
      };
      groupField.append(groupLabel, groupInput);

      const threadField = node('div', undefined, 'form-field');
      const threadInputId = `r123-route-thread-${idx}`;
      const threadLabel = node('label', 'ID темы / топика (необязательно, > 0)');
      threadLabel.htmlFor = threadInputId;
      const threadInput = node('input');
      threadInput.id = threadInputId;
      threadInput.type = 'text';
      threadInput.inputMode = 'numeric';
      threadInput.autocomplete = 'off';
      threadInput.placeholder = 'Например: 42';
      threadInput.maxLength = 10;
      threadInput.value = row.thread_id;
      threadInput.className = 'r123-route-thread';
      threadInput.oninput = () => {
        row.thread_id = threadInput.value.trim();
        invalidateRoutesReview();
      };
      threadField.append(threadLabel, threadInput);

      grid.append(groupField, threadField);
      card.append(title, meta, enabledField, grid);

      if (row.event_family !== '__default__') {
        const rowActions = node('div', undefined, 'actions');
        const removeBtn = node('button', 'Удалить override (использовать __default__)');
        removeBtn.type = 'button';
        removeBtn.className = 'r123-route-remove';
        removeBtn.onclick = () => {
          routeRows.splice(idx, 1);
          invalidateRoutesReview();
          renderRouteRows();
        };
        rowActions.append(removeBtn);
        card.append(rowActions);
      }

      list.append(card);
    });
  }

  function validateAndBuildRoutesPayload() {
    const errors = [];
    const seenSelectors = new Set();
    const compiledRoutes = [];

    for (const row of routeRows) {
      const label = selectorLabel(row.event_family, row.kind);
      const fam = String(row.event_family || '').trim();
      const needsKind = GENERATION_FAMILIES.has(fam);
      const kind = needsKind ? String(row.kind || '').trim() : null;

      if (!FAMILY_LABEL_MAP[fam]) {
        errors.push(`Недопустимое семейство событий: ${fam}`);
        continue;
      }
      if (needsKind && !KIND_LABEL_MAP[kind]) {
        errors.push(`${label}: для generation.* обязателен kind (image/video/audio/music).`);
        continue;
      }
      if (!needsKind && kind !== null) {
        errors.push(`${label}: для не-generation события kind должен быть null.`);
        continue;
      }

      const key = selectorKey(fam, kind);
      if (seenSelectors.has(key)) {
        errors.push(`Дублирующийся selector: ${label}`);
        continue;
      }
      seenSelectors.add(key);

      const g = parseDecimalGroupId(row.group_id);
      if (!g.ok) {
        errors.push(`${label}: ${g.error}`);
        continue;
      }
      const t = parseDecimalThreadId(row.thread_id);
      if (!t.ok) {
        errors.push(`${label}: ${t.error}`);
        continue;
      }
      if (!t.empty && g.empty) {
        errors.push(`${label}: ID темы (thread_id) нельзя задать без ID группы.`);
        continue;
      }
      if (row.enabled && g.empty) {
        errors.push(`${label}: для включённого маршрута обязателен отрицательный ID группы.`);
        continue;
      }

      compiledRoutes.push({
        event_family: fam,
        kind,
        enabled: Boolean(row.enabled),
        group_id: g.value,
        thread_id: t.value,
      });
    }

    const reason = (el('r123-routes-reason')?.value || '').trim();
    if (!reason || reason.length > 200) {
      errors.push('Укажите причину изменения маршрутов (от 1 до 200 символов).');
    }

    return { errors, routes: compiledRoutes, reason };
  }

  function runLocalRoutesCheck() {
    const box = el('r123-routes-check-summary');
    const result = validateAndBuildRoutesPayload();
    if (box) {
      box.hidden = false;
      box.replaceChildren();
    }
    if (result.errors.length) {
      localCheckPassed = false;
      if (box) {
        box.append(node('h4', 'Локальная проверка выявила ошибки'));
        const ul = node('ul');
        for (const msg of result.errors) ul.append(node('li', msg));
        box.append(ul);
      }
      setStatus('r123-routes-status', result.errors[0], true);
      syncRoutesSaveAvailability();
      return null;
    }

    localCheckPassed = true;
    if (box) {
      box.append(
        node('h4', 'Локальная проверка пройдена (не заменяет серверную проверку и тест в Telegram)'),
        node('p', `Подготовлено правил: ${result.routes.length}. Ожидаемая ревизия: ${currentRevision ?? '—'}.`),
        node('p', 'Локальная проверка не отправляет запросы в Telegram и не подтверждает права бота в группе.', 'muted'),
      );
      for (const r of result.routes) {
        box.append(
          node(
            'p',
            `${selectorLabel(r.event_family, r.kind)} -> ${r.enabled ? 'Включён' : 'Отключён (suppressed)'} · group_id=${r.group_id ?? 'null'}${r.thread_id ? ` · thread_id=${r.thread_id}` : ''}`,
          ),
        );
      }
    }
    setStatus('r123-routes-status', 'Локальная конфигурация корректна. Отметьте подтверждение и сохраните batch (API112).');
    syncRoutesSaveAvailability();
    return result;
  }

  function addOverrideRow(family, kind) {
    const needsKind = GENERATION_FAMILIES.has(family);
    const resolvedKind = needsKind ? (kind || 'image') : null;
    const key = selectorKey(family, resolvedKind);
    if (routeRows.some(r => selectorKey(r.event_family, r.kind) === key)) {
      setStatus('r123-routes-status', `Правило для «${selectorLabel(family, resolvedKind)}» уже есть в списке.`, true);
      return;
    }
    routeRows.push({
      event_family: family,
      kind: resolvedKind,
      is_default: family === '__default__',
      enabled: family === '__default__' ? false : true,
      group_id: '',
      thread_id: '',
      state: 'draft',
    });
    invalidateRoutesReview();
    renderRouteRows();
    setStatus('r123-routes-status', `Добавлено правило: ${selectorLabel(family, resolvedKind)}.`);
  }

  function addAllCategoryQuickRows() {
    const presets = [
      ['__default__', null],
      ['finance.topup.credited', null],
      ['generation.succeeded', 'image'],
      ['generation.succeeded', 'video'],
      ['generation.succeeded', 'audio'],
      ['generation.succeeded', 'music'],
      ['support.ticket_created', null],
    ];
    let added = 0;
    for (const [fam, kind] of presets) {
      const key = selectorKey(fam, kind);
      if (!routeRows.some(r => selectorKey(r.event_family, r.kind) === key)) {
        routeRows.push({
          event_family: fam,
          kind,
          is_default: fam === '__default__',
          enabled: false,
          group_id: '',
          thread_id: '',
          state: 'draft',
        });
        added++;
      }
    }
    if (added > 0) {
      invalidateRoutesReview();
      renderRouteRows();
      setStatus('r123-routes-status', `Добавлено шаблонных правил: ${added}. Задайте ID групп и включите нужные маршруты.`);
    } else {
      setStatus('r123-routes-status', 'Базовые правила для всех 6 категорий уже присутствуют в списке.');
    }
  }

  function ensureRoutesView() {
    const sec = getRoutesContainer();
    if (!sec) return null;
    if (routesBuilt && el('r123-routes-view')) return sec;
    routesBuilt = true;

    const wrap = node('div');
    wrap.id = 'r123-routes-view';

    const h1 = node('h1', 'Группы и темы уведомлений (A83)');
    h1.tabIndex = -1;
    const lead = node('p', 'Маршрутизация событий Top-up, четырёх студий генерации (Фото, Видео, Озвучка текста, Музыка) и обращений по группам и топикам Telegram', 'lead');
    const notice = node(
      'p',
      'Изменение group_id/thread_id не подтверждает доступ бота к группе. Промежуточные и отложенные доставки сохраняют ревизию маршрута на момент события. Секреты и приватные URL в уведомлениях запрещены.',
      'notice',
    );

    const badgeRow = node('div', undefined, 'actions');
    const badge = node('span', 'Статус: не загружено', 'badge');
    badge.id = 'r123-routes-badge';
    const revBadge = node('span', 'Ревизия: —', 'badge');
    revBadge.id = 'r123-routes-revision';
    badgeRow.append(badge, revBadge);

    const toolbar = node('div', undefined, 'actions');
    const reloadBtn = node('button', 'Обновить маршруты');
    reloadBtn.id = 'r123-routes-reload';
    reloadBtn.type = 'button';
    reloadBtn.onclick = () => void loadRoutes();

    const historyBtn = node('button', 'История доставки (A84) →');
    historyBtn.id = 'r123-open-deliveries';
    historyBtn.type = 'button';
    historyBtn.onclick = () => {
      if (usesSeparateDeliveriesSection() && typeof host()?.navigateAdmin === 'function') {
        host().navigateAdmin('notification-deliveries');
      } else {
        void loadDeliveries();
      }
    };

    const backSettingsBtn = node('button', '← Общие настройки (A73)');
    backSettingsBtn.id = 'r123-routes-back-settings';
    backSettingsBtn.type = 'button';
    backSettingsBtn.onclick = () => host()?.navigateAdmin?.('settings');

    toolbar.append(reloadBtn, historyBtn, backSettingsBtn);

    const status = node('p', '', 'notice');
    status.id = 'r123-routes-status';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');

    const addPanel = node('section', undefined, 'card');
    addPanel.append(node('h2', 'Добавить или заполнить селектор (event_family, kind)'));
    const addGrid = node('div', undefined, 'r114-field-grid');

    const addFamField = node('div', undefined, 'form-field');
    const addFamLabel = node('label', 'Семейство событий (event_family)');
    addFamLabel.htmlFor = 'r123-add-family';
    const addFamSel = node('select');
    addFamSel.id = 'r123-add-family';
    for (const opt of EVENT_FAMILIES) addFamSel.append(new Option(opt.label, opt.value));
    addFamField.append(addFamLabel, addFamSel);

    const addKindField = node('div', undefined, 'form-field');
    addKindField.id = 'r123-add-kind-field';
    addKindField.hidden = true;
    const addKindLabel = node('label', 'Категория студии (kind)');
    addKindLabel.htmlFor = 'r123-add-kind';
    const addKindSel = node('select');
    addKindSel.id = 'r123-add-kind';
    addKindSel.disabled = true;
    for (const opt of KIND_OPTIONS) addKindSel.append(new Option(opt.label, opt.value));
    addKindField.append(addKindLabel, addKindSel);

    addFamSel.onchange = () => {
      const needsKind = GENERATION_FAMILIES.has(addFamSel.value);
      addKindField.hidden = !needsKind;
      addKindSel.disabled = !needsKind;
    };

    addGrid.append(addFamField, addKindField);

    const addActions = node('div', undefined, 'actions');
    const addBtn = node('button', '+ Добавить правило');
    addBtn.id = 'r123-add-route-btn';
    addBtn.type = 'button';
    addBtn.onclick = () => addOverrideRow(addFamSel.value, addKindSel.value);

    const quickAddBtn = node('button', 'Подготовить 6 категорий + default');
    quickAddBtn.id = 'r123-quick-categories-btn';
    quickAddBtn.type = 'button';
    quickAddBtn.onclick = () => addAllCategoryQuickRows();

    addActions.append(addBtn, quickAddBtn);
    addPanel.append(addGrid, addActions);

    const list = node('div', undefined, 'r114-list');
    list.id = 'r123-routes-list';

    const savePanel = node('section', undefined, 'card');
    savePanel.append(node('h2', 'Сохранение конфигурации маршрутов (CAS · API112)'));
    const reasonField = node('div', undefined, 'form-field');
    const reasonLabel = node('label', 'Причина изменения (обязательно, 1..200 символов)');
    reasonLabel.htmlFor = 'r123-routes-reason';
    const reasonInput = node('input');
    reasonInput.id = 'r123-routes-reason';
    reasonInput.maxLength = 200;
    reasonInput.required = true;
    reasonInput.placeholder = 'Например: Настройка группы уведомлений для студий и пополнений';
    reasonInput.oninput = () => {
      saveOp = null;
      syncRoutesSaveAvailability();
    };
    reasonField.append(reasonLabel, reasonInput);

    const checkBtn = node('button', 'Проверить конфигурацию локально');
    checkBtn.id = 'r123-routes-check-btn';
    checkBtn.type = 'button';
    checkBtn.onclick = () => runLocalRoutesCheck();

    const checkSummary = node('div', undefined, 'r114-preview-box');
    checkSummary.id = 'r123-routes-check-summary';
    checkSummary.hidden = true;

    const confirmLabel = node('label');
    const confirmCheck = node('input');
    confirmCheck.id = 'r123-routes-confirm-check';
    confirmCheck.type = 'checkbox';
    confirmCheck.onchange = () => syncRoutesSaveAvailability();
    confirmLabel.append(confirmCheck, document.createTextNode(' Подтверждаю публикацию показанной конфигурации маршрутов (без скрытого применения до нажатия кнопки)'));

    const saveActions = node('div', undefined, 'actions');
    const saveBtn = node('button', 'Сохранить маршруты (API112)');
    saveBtn.id = 'r123-routes-save';
    saveBtn.type = 'button';
    saveBtn.className = 'primary';
    saveBtn.disabled = true;
    saveBtn.onclick = () => void submitSaveRoutes();
    saveActions.append(checkBtn, saveBtn);

    savePanel.append(reasonField, checkSummary, confirmLabel, saveActions);

    const testPanel = node('section', undefined, 'card');
    testPanel.append(
      node('h2', 'Синтетический Test-Send (API113)'),
      node('p', 'Отправляет тестовое уведомление строго в заранее одобренную владельцем тестовую цель для текущей ревизии маршрута. Реальные платежи, генерации и обращения не создаются.', 'muted'),
    );

    const testGrid = node('div', undefined, 'r114-field-grid');
    const testFamField = node('div', undefined, 'form-field');
    const testFamLabel = node('label', 'Семейство событий для test-send');
    testFamLabel.htmlFor = 'r123-test-family';
    const testFamSel = node('select');
    testFamSel.id = 'r123-test-family';
    for (const opt of EVENT_FAMILIES.filter(o => o.value !== '__default__')) {
      testFamSel.append(new Option(opt.label, opt.value));
    }
    testFamSel.onchange = () => {
      testOp = null;
      syncTestSendAvailability();
    };
    testFamField.append(testFamLabel, testFamSel);

    const testKindField = node('div', undefined, 'form-field');
    testKindField.id = 'r123-test-kind-field';
    testKindField.hidden = true;
    const testKindLabel = node('label', 'Категория студии (kind)');
    testKindLabel.htmlFor = 'r123-test-kind';
    const testKindSel = node('select');
    testKindSel.id = 'r123-test-kind';
    testKindSel.disabled = true;
    for (const opt of KIND_OPTIONS) testKindSel.append(new Option(opt.label, opt.value));
    testKindSel.onchange = () => { testOp = null; };
    testKindField.append(testKindLabel, testKindSel);

    const testRevField = node('div', undefined, 'form-field');
    const testRevLabel = node('label', 'Целевая ревизия (target_revision)');
    testRevLabel.htmlFor = 'r123-test-target-rev';
    const testRevInput = node('input');
    testRevInput.id = 'r123-test-target-rev';
    testRevInput.readOnly = true;
    testRevField.append(testRevLabel, testRevInput);

    testGrid.append(testFamField, testKindField, testRevField);

    const testConfirmLabel = node('label');
    const testConfirmCheck = node('input');
    testConfirmCheck.id = 'r123-test-confirm-check';
    testConfirmCheck.type = 'checkbox';
    testConfirmCheck.onchange = () => syncTestSendAvailability();
    testConfirmLabel.append(testConfirmCheck, document.createTextNode(' Подтверждаю отправку test-send в одобренную владельцем цель без бизнес-мутаций'));

    const testActions = node('div', undefined, 'actions');
    const testBtn = node('button', 'Выполнить Test-send (API113)');
    testBtn.id = 'r123-test-send-btn';
    testBtn.type = 'button';
    testBtn.disabled = true;
    testBtn.onclick = () => void submitTestSend();
    testActions.append(testBtn);

    const testResult = node('div', undefined, 'r114-preview-box');
    testResult.id = 'r123-test-result';
    testResult.hidden = true;

    testPanel.append(testGrid, testConfirmLabel, testActions, testResult);

    wrap.append(h1, lead, notice, badgeRow, toolbar, status, addPanel, list, savePanel, testPanel);

    if (usesSeparateDeliveriesSection()) {
      sec.replaceChildren(wrap);
    } else {
      sharedSingleSectionMode = true;
      if (!el('r123-deliveries-view')) {
        sec.replaceChildren(wrap);
      } else if (!el('r123-routes-view')) {
        sec.prepend(wrap);
      }
    }
    return sec;
  }

  function showSubView(view) {
    activeSubView = view;
    const rView = el('r123-routes-view');
    const dView = el('r123-deliveries-view');
    if (usesSeparateDeliveriesSection()) {
      if (rView) rView.hidden = false;
      if (dView) dView.hidden = false;
      return;
    }
    if (rView) rView.hidden = view !== 'routes';
    if (dView) dView.hidden = view !== 'deliveries';
  }

  async function loadRoutes() {
    ensureRoutesView();
    showSubView('routes');
    const seq = ++routesSeq;
    setStatus('r123-routes-status', 'Загрузка маршрутов уведомлений…');
    invalidateRoutesReview();
    if (el('r123-test-confirm-check')) el('r123-test-confirm-check').checked = false;
    syncTestSendAvailability();

    try {
      const data = await apiRequest('/api/v1/admin/notification-routes?limit=50');
      if (seq !== routesSeq || !isAuthenticated()) return;
      const rawItems = Array.isArray(data?.items)
        ? data.items
        : Array.isArray(data?.routes)
          ? data.routes
          : [];
      currentRevision = String(data?.revision ?? data?.head_revision ?? '0');
      configuredStatus = data?.configured_status ?? 'configured_unverified';
      routeRows = rawItems.map(normalizeRouteFromServer);
      updateHeaderBadges();
      renderRouteRows();
      syncRoutesSaveAvailability();
      syncTestSendAvailability();
      setStatus(
        'r123-routes-status',
        routeRows.length
          ? `Загружено правил: ${routeRows.length} (ревизия ${currentRevision}).`
          : `Маршруты не настроены (базовая ревизия ${currentRevision}). Добавьте __default__ или правила категорий.`,
      );
    } catch (error) {
      if (seq === routesSeq) {
        setStatus('r123-routes-status', formatError(error), true);
      }
    }
  }

  async function submitSaveRoutes() {
    const seq = routesSeq;
    const validated = validateAndBuildRoutesPayload();
    if (validated.errors.length) {
      setStatus('r123-routes-status', validated.errors[0], true);
      return;
    }
    if (currentRevision === null) {
      setStatus('r123-routes-status', 'Сначала загрузите текущую ревизию маршрутов.', true);
      return;
    }

    await runMutation(async () => {
      const payload = {
        expected_revision: String(currentRevision),
        reason: validated.reason,
        routes: validated.routes,
      };
      saveOp = opKey(saveOp, payload);
      setStatus('r123-routes-status', 'Сохранение маршрутов уведомлений…');
      try {
        const res = await apiRequest('/api/v1/admin/notification-routes', {
          method: 'PUT',
          headers: { 'Idempotency-Key': saveOp.key },
          body: JSON.stringify(payload),
        });
        if (seq !== routesSeq || !isAuthenticated()) return;
        const savedRoutes = Array.isArray(res?.routes)
          ? res.routes
          : Array.isArray(res?.items)
            ? res.items
            : payload.routes;
        currentRevision = String(res?.revision ?? res?.head_revision ?? currentRevision);
        configuredStatus = res?.configured_status ?? 'configured_unverified';
        routeRows = savedRoutes.map(normalizeRouteFromServer);
        saveOp = null;
        if (el('r123-routes-reason')) el('r123-routes-reason').value = '';
        invalidateRoutesReview();
        updateHeaderBadges();
        renderRouteRows();
        syncRoutesSaveAvailability();
        syncTestSendAvailability();
        setStatus(
          'r123-routes-status',
          `Маршруты сохранены сервером (новая ревизия ${currentRevision}). Изменение действует только на будущие события.`,
        );
      } catch (error) {
        if (seq === routesSeq) {
          if (error?.status === 409) {
            if (el('r123-routes-confirm-check')) el('r123-routes-confirm-check').checked = false;
            syncRoutesSaveAvailability();
          }
          setStatus('r123-routes-status', formatError(error), true);
        }
      }
    });
  }

  async function submitTestSend() {
    const seq = routesSeq;
    const famSel = el('r123-test-family');
    const kindSel = el('r123-test-kind');
    const resultBox = el('r123-test-result');
    if (!famSel || currentRevision === null) return;

    const family = famSel.value;
    const needsKind = GENERATION_FAMILIES.has(family);
    const kind = needsKind ? (kindSel?.value || 'image') : null;

    await runMutation(async () => {
      const payload = {
        event_family: family,
        kind,
        target_revision: String(currentRevision),
      };
      testOp = opKey(testOp, payload);
      setStatus('r123-routes-status', 'Отправка синтетического test-send…');
      try {
        const res = await apiRequest('/api/v1/admin/notification-routes/test', {
          method: 'POST',
          headers: { 'Idempotency-Key': testOp.key },
          body: JSON.stringify(payload),
        });
        if (seq !== routesSeq || !isAuthenticated()) return;
        const deliveryId = res?.delivery_id ?? res?.id ?? 'н/д';
        const deliveryState = res?.state ?? 'pending';
        if (resultBox) {
          resultBox.hidden = false;
          resultBox.replaceChildren(
            node('h4', 'Результат постановки test-send'),
            node('p', `delivery_id: ${deliveryId} · state: ${deliveryState}`),
            node('p', 'Статус pending означает запись в очередь outbox, а не подтверждённую доставку в Telegram. Проверьте исход в «История доставки (A84)».', 'muted'),
          );
        }
        testOp = null;
        if (el('r123-test-confirm-check')) el('r123-test-confirm-check').checked = false;
        syncTestSendAvailability();
        setStatus('r123-routes-status', `Test-send поставлен в очередь: ${deliveryId} (${deliveryState}).`);
      } catch (error) {
        if (seq === routesSeq) {
          if (resultBox) {
            resultBox.hidden = false;
            resultBox.replaceChildren(
              node('h4', 'Test-send отклонён сервером'),
              node('p', formatError(error), 'error'),
            );
          }
          setStatus('r123-routes-status', formatError(error), true);
        }
      }
    });
  }

  /* ==================== A84: DELIVERY HISTORY & RECONCILE ==================== */

  function ensureDeliveriesView() {
    const sec = getDeliveriesContainer();
    if (!sec) return null;
    if (deliveriesBuilt && el('r123-deliveries-view')) return sec;
    deliveriesBuilt = true;

    const wrap = node('div');
    wrap.id = 'r123-deliveries-view';

    const h1 = node('h1', 'История доставки уведомлений (A84)');
    h1.tabIndex = -1;
    const lead = node('p', 'Состояния outbox, ревизии маршрута, лимиты попыток и сверка неизвестного исхода по доказательству', 'lead');
    const notice = node(
      'p',
      'Ошибки доставки не откатывают пополнения, задания и обращения. Для записей со статусом unknown слепой повтор запрещён — доступна только сверка (API125) по документальному подтверждению sent или not_sent.',
      'notice',
    );

    const toolbar = node('div', undefined, 'r114-toolbar');
    const filterGrid = node('div', undefined, 'r114-field-grid');

    const statusField = node('div', undefined, 'form-field');
    const statusLabel = node('label', 'Фильтр по статусу');
    statusLabel.htmlFor = 'r123-deliv-filter-status';
    const statusSel = node('select');
    statusSel.id = 'r123-deliv-filter-status';
    for (const [val, lbl] of [
      ['', 'Все статусы'],
      ['pending', 'pending'],
      ['claimed', 'claimed'],
      ['sending', 'sending'],
      ['sent', 'sent'],
      ['retry_wait', 'retry_wait'],
      ['unavailable', 'unavailable'],
      ['failed', 'failed'],
      ['unknown', 'unknown (требуется сверка)'],
      ['suppressed', 'suppressed'],
    ]) {
      statusSel.append(new Option(lbl, val));
    }
    statusSel.onchange = () => {
      deliveriesCursor = null;
      deliveriesCursorHistory.length = 0;
      void loadDeliveries();
    };
    statusField.append(statusLabel, statusSel);

    const eventField = node('div', undefined, 'form-field');
    const eventLabel = node('label', 'Фильтр по event_id (UUID, необязательно)');
    eventLabel.htmlFor = 'r123-deliv-filter-event';
    const eventInput = node('input');
    eventInput.id = 'r123-deliv-filter-event';
    eventInput.maxLength = 36;
    eventInput.placeholder = '00000000-0000-4000-8000-000000000001';
    eventField.append(eventLabel, eventInput);

    filterGrid.append(statusField, eventField);

    const actions = node('div', undefined, 'actions');
    const reloadBtn = node('button', 'Обновить историю');
    reloadBtn.id = 'r123-deliv-reload';
    reloadBtn.type = 'button';
    reloadBtn.onclick = () => {
      deliveriesCursor = null;
      deliveriesCursorHistory.length = 0;
      void loadDeliveries();
    };

    const backRoutesBtn = node('button', '← Настройки групп и тем (A83)');
    backRoutesBtn.id = 'r123-deliv-back-routes';
    backRoutesBtn.type = 'button';
    backRoutesBtn.onclick = () => {
      if (usesSeparateDeliveriesSection() && typeof host()?.navigateAdmin === 'function') {
        host().navigateAdmin('notifications');
      } else {
        void loadRoutes();
      }
    };
    actions.append(reloadBtn, backRoutesBtn);
    toolbar.append(filterGrid, actions);

    const status = node('p', '', 'notice');
    status.id = 'r123-deliv-status';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');

    const list = node('div', undefined, 'r114-list');
    list.id = 'r123-deliv-list';

    const paging = node('div', undefined, 'paging');
    const prevBtn = node('button', 'Предыдущая страница');
    prevBtn.id = 'r123-deliv-prev';
    prevBtn.type = 'button';
    prevBtn.disabled = true;
    prevBtn.onclick = () => {
      if (!deliveriesCursorHistory.length) return;
      deliveriesCursor = deliveriesCursorHistory.pop() ?? null;
      void loadDeliveries();
    };

    const nextBtn = node('button', 'Следующая страница');
    nextBtn.id = 'r123-deliv-next';
    nextBtn.type = 'button';
    nextBtn.disabled = true;
    nextBtn.onclick = () => {
      if (!deliveriesNextCursor) return;
      deliveriesCursorHistory.push(deliveriesCursor);
      deliveriesCursor = deliveriesNextCursor;
      void loadDeliveries();
    };
    paging.append(prevBtn, nextBtn);

    wrap.append(h1, lead, notice, toolbar, status, list, paging);

    if (usesSeparateDeliveriesSection()) {
      sec.replaceChildren(wrap);
    } else {
      sharedSingleSectionMode = true;
      sec.append(wrap);
    }
    return sec;
  }

  function renderDeliveryRows() {
    const list = el('r123-deliv-list');
    if (!list) return;
    list.replaceChildren();

    if (!deliveriesItems.length) {
      list.append(node('p', 'Записей доставки уведомлений не найдено.', 'muted'));
      return;
    }

    for (const item of deliveriesItems) {
      const deliveryId = String(item.id ?? item.delivery_id ?? '');
      const rev = String(item.revision ?? '0');
      const state = String(item.state ?? 'pending');
      const eventType = String(item.event_type ?? item.event_family ?? '—');
      const kind = item.kind ? String(item.kind) : null;
      const routeRev = item.route_revision !== undefined && item.route_revision !== null
        ? String(item.route_revision)
        : '—';
      const attempts = item.attempts ?? 0;
      const maxAttempts = item.max_attempts ?? 5;
      const lastError = item.last_error ?? item.error_code ?? item.suppressed_reason ?? null;

      const card = node('article', undefined, 'card r114-item-card');
      card.dataset.deliveryId = deliveryId;
      card.dataset.state = state;

      const heading = node('h3', `${eventType}${kind ? ` (${kind})` : ''}${item.is_synthetic ? ' · synthetic test' : ''}`);
      const idLine = node('p', `delivery_id: ${deliveryId}`);
      const stateLine = node('p', `Состояние: ${DELIVERY_STATE_LABELS[state] || state} · Попытки: ${attempts}/${maxAttempts} · route_revision: ${routeRev} · revision: ${rev}`);
      const timingLine = node(
        'p',
        `next_at: ${item.next_at || '—'} · deadline_at: ${item.deadline_at || '—'}`,
        'muted',
      );

      card.append(heading, idLine, stateLine, timingLine);

      if (lastError) {
        card.append(node('p', `Безопасная причина/ошибка: ${lastError}`, state === 'sent' ? 'muted' : 'error'));
      }

      const detailBtn = node('button', expandedDeliveryId === deliveryId ? 'Скрыть детали события' : 'Просмотреть событие');
      detailBtn.type = 'button';
      detailBtn.className = 'r123-deliv-inspect';
      detailBtn.onclick = () => {
        expandedDeliveryId = expandedDeliveryId === deliveryId ? null : deliveryId;
        renderDeliveryRows();
      };
      const btnRow = node('div', undefined, 'actions');
      btnRow.append(detailBtn);
      card.append(btnRow);

      if (expandedDeliveryId === deliveryId) {
        const safeView = redactSecrets({
          delivery_id: deliveryId,
          event_id: item.event_id ?? null,
          event_type: eventType,
          kind,
          route_revision: routeRev,
          revision: rev,
          state,
          attempts,
          max_attempts: maxAttempts,
          next_at: item.next_at ?? null,
          deadline_at: item.deadline_at ?? null,
          last_error: lastError,
          is_synthetic: Boolean(item.is_synthetic),
          created_at: item.created_at ?? null,
          updated_at: item.updated_at ?? null,
        });
        card.append(node('pre', JSON.stringify(safeView, null, 2)));
      }

      if (state === 'unknown') {
        const recBox = node('div', undefined, 'r114-preview-box r123-reconcile-box');
        recBox.append(
          node('h4', 'Сверка неизвестного исхода (API125)'),
          node('p', 'Исход отправки неизвестен (0 автоматических повторов). Укажите документальное доказательство sent или not_sent; слепая повторная отправка невозможна.', 'muted'),
        );

        const expField = node('div', undefined, 'form-field');
        const expLabel = node('label', 'expected_revision (текущая ревизия outbox)');
        const expInput = node('input');
        expInput.type = 'text';
        expInput.readOnly = true;
        expInput.value = rev;
        expInput.className = 'r123-reconcile-expected-rev';
        expField.append(expLabel, expInput);

        const outField = node('div', undefined, 'form-field');
        const outLabel = node('label', 'Подтверждённый исход (confirmed_outcome)');
        const outSel = node('select');
        outSel.className = 'r123-reconcile-outcome';
        outSel.append(
          new Option('— Выберите подтверждённый исход —', ''),
          new Option('sent — подтверждено доставленным в Telegram (не переотправлять)', 'sent'),
          new Option('not_sent — подтверждено НЕ доставленным (вернуть в retry_wait / failed)', 'not_sent'),
        );
        outField.append(outLabel, outSel);

        const evField = node('div', undefined, 'form-field');
        const evLabel = node('label', 'Ссылка/ссылка на доказательство (evidence_ref, >= 8 символов)');
        const evInput = node('input');
        evInput.type = 'text';
        evInput.maxLength = 200;
        evInput.placeholder = 'tg-chat-audit:msg-4210-confirmed';
        evInput.className = 'r123-reconcile-evidence';
        evField.append(evLabel, evInput);

        const reasonField = node('div', undefined, 'form-field');
        const reasonLabel = node('label', 'Причина сверки (reason, 1..200 символов)');
        const reasonInput = node('input');
        reasonInput.type = 'text';
        reasonInput.maxLength = 200;
        reasonInput.placeholder = 'Подтверждено по логу модератора в группе';
        reasonInput.className = 'r123-reconcile-reason';
        reasonField.append(reasonLabel, reasonInput);

        const confirmLabel = node('label');
        const confirmCheck = node('input');
        confirmCheck.type = 'checkbox';
        confirmCheck.className = 'r123-reconcile-check';
        confirmLabel.append(confirmCheck, document.createTextNode(' Подтверждаю, что исход проверен по надёжному доказательству'));

        const submitBtn = node('button', 'Подтвердить сверку (API125)');
        submitBtn.type = 'button';
        submitBtn.className = 'primary r123-reconcile-submit';
        submitBtn.disabled = true;

        const syncReconcileReady = () => {
          const validOutcome = outSel.value === 'sent' || outSel.value === 'not_sent';
          const validEvidence = evInput.value.trim().length >= 8;
          const validReason = reasonInput.value.trim().length >= 1 && reasonInput.value.trim().length <= 200;
          submitBtn.disabled = !(confirmCheck.checked && validOutcome && validEvidence && validReason);
        };

        outSel.onchange = syncReconcileReady;
        evInput.oninput = syncReconcileReady;
        reasonInput.oninput = syncReconcileReady;
        confirmCheck.onchange = syncReconcileReady;

        submitBtn.onclick = () => void submitReconcile(deliveryId, rev, outSel.value, evInput.value.trim(), reasonInput.value.trim());

        recBox.append(expField, outField, evField, reasonField, confirmLabel, submitBtn);
        card.append(recBox);
      }

      list.append(card);
    }
  }

  async function loadDeliveries() {
    ensureDeliveriesView();
    showSubView('deliveries');
    const seq = ++deliveriesSeq;

    const eventVal = (el('r123-deliv-filter-event')?.value || '').trim();
    if (eventVal && !UUID_RE.test(eventVal)) {
      setStatus('r123-deliv-status', 'Фильтр event_id должен быть корректным UUID.', true);
      return;
    }

    const listEl = el('r123-deliv-list');
    if (listEl) listEl.setAttribute('aria-busy', 'true');
    setStatus('r123-deliv-status', 'Загрузка истории доставки уведомлений…');

    try {
      const q = new URLSearchParams({ limit: '20' });
      const statusVal = el('r123-deliv-filter-status')?.value || '';
      if (statusVal) q.set('status', statusVal);
      if (eventVal) q.set('event_id', eventVal);
      if (deliveriesCursor) q.set('cursor', deliveriesCursor);

      const data = await apiRequest('/api/v1/admin/notification-deliveries?' + q.toString());
      if (seq !== deliveriesSeq || !isAuthenticated()) return;

      deliveriesItems = Array.isArray(data?.items) ? data.items : [];
      deliveriesNextCursor = data?.next_cursor ?? null;
      if (el('r123-deliv-prev')) el('r123-deliv-prev').disabled = !deliveriesCursorHistory.length;
      if (el('r123-deliv-next')) el('r123-deliv-next').disabled = !deliveriesNextCursor;

      renderDeliveryRows();
      setStatus(
        'r123-deliv-status',
        deliveriesItems.length
          ? `Показано доставок: ${deliveriesItems.length}.`
          : 'Записей доставки уведомлений не найдено.',
      );
    } catch (error) {
      if (seq === deliveriesSeq) {
        setStatus('r123-deliv-status', formatError(error), true);
      }
    } finally {
      if (listEl) listEl.removeAttribute('aria-busy');
    }
  }

  async function submitReconcile(deliveryId, expectedRevision, confirmedOutcome, evidenceRef, reason) {
    const seq = deliveriesSeq;
    await runMutation(async () => {
      const payload = {
        expected_revision: String(expectedRevision),
        confirmed_outcome: confirmedOutcome,
        evidence_ref: evidenceRef,
        reason,
      };
      const nextOp = opKey(reconcileOps.get(deliveryId), payload);
      reconcileOps.set(deliveryId, nextOp);
      setStatus('r123-deliv-status', `Отправка сверки доставки ${deliveryId}…`);

      try {
        const res = await apiRequest(`/api/v1/admin/notification-deliveries/${encodeURIComponent(deliveryId)}/reconcile`, {
          method: 'POST',
          headers: { 'Idempotency-Key': nextOp.key },
          body: JSON.stringify(payload),
        });
        if (seq !== deliveriesSeq || !isAuthenticated()) return;
        reconcileOps.delete(deliveryId);
        await loadDeliveries();
        if (seq !== deliveriesSeq || !isAuthenticated()) return;
        const newState = res?.state ?? confirmedOutcome;
        setStatus('r123-deliv-status', `Сверка подтверждена сервером: ${deliveryId} -> ${newState}.`);
      } catch (error) {
        if (seq === deliveriesSeq) {
          setStatus('r123-deliv-status', formatError(error), true);
        }
      }
    });
  }

  function reset() {
    routesSeq++;
    deliveriesSeq++;
    currentRevision = null;
    configuredStatus = null;
    routeRows = [];
    localCheckPassed = false;
    saveOp = null;
    testOp = null;

    deliveriesCursor = null;
    deliveriesNextCursor = null;
    deliveriesCursorHistory.length = 0;
    deliveriesItems = [];
    expandedDeliveryId = null;
    reconcileOps.clear();
    activeSubView = 'routes';

    for (const id of ['r123-routes-list', 'r123-routes-check-summary', 'r123-test-result', 'r123-deliv-list']) {
      el(id)?.replaceChildren();
    }
    for (const id of ['r123-routes-check-summary', 'r123-test-result']) {
      if (el(id)) el(id).hidden = true;
    }
    for (const id of ['r123-routes-reason', 'r123-test-target-rev', 'r123-deliv-filter-event']) {
      if (el(id)) el(id).value = '';
    }
    for (const id of ['r123-routes-confirm-check', 'r123-test-confirm-check']) {
      if (el(id)) el(id).checked = false;
    }
    for (const id of ['r123-routes-save', 'r123-test-send-btn', 'r123-deliv-prev', 'r123-deliv-next']) {
      if (el(id)) el(id).disabled = true;
    }
    setStatus('r123-routes-status', '');
    setStatus('r123-deliv-status', '');
    updateHeaderBadges();
    if (sharedSingleSectionMode) showSubView('routes');
  }

  function init(options = {}) {
    if (options.host) customHost = options.host;
    if (options.routesContainer) customRoutesContainer = options.routesContainer;
    if (options.deliveriesContainer) customDeliveriesContainer = options.deliveriesContainer;
    routesBuilt = false;
    deliveriesBuilt = false;
    sharedSingleSectionMode = false;
  }

  function mount(options = {}) {
    init(options);
    ensureRoutesView();
    if (usesSeparateDeliveriesSection()) ensureDeliveriesView();
  }

  window.R123Notifications = {
    init,
    mount,
    load: loadRoutes,
    loadRoutes,
    openRoutes: loadRoutes,
    loadDeliveries,
    openDeliveries: loadDeliveries,
    reset,
  };
})();
