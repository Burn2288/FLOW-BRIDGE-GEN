/* R1-19: Admin Finance Hub (A63), Payment Gateways (A64-A65), Topup Presets & Menu Preview (A66-A68). */
'use strict';
(() => {
  const host = window.__r114AdminHost;
  if (!host) return;

  const ZERO_GATEWAYS_MESSAGE = 'На данный момент пополнения не принимаются';
  const SECRET_KEY_RE = /^(secret|secret_value|api_key|access_token|refresh_token|token|password|_private|authorization|credentials_raw|raw_secret|x_secret)$/i;

  const AVAILABILITY_LABELS = {
    ready: 'Готов к приёму (ready)',
    disabled: 'Отключён (disabled)',
    unconfigured: 'Не настроен (unconfigured)',
    unavailable: 'Недоступен (unavailable)',
    deployment_prohibited: 'Запрещён политикой развёртывания (deployment_prohibited)',
  };

  let financeBuilt = false;
  let gatewaysBuilt = false;
  let presetsBuilt = false;

  let gatewaysSeq = 0;
  let presetsSeq = 0;
  let gatewaysCache = [];
  let gatewayCurrent = null;
  let gatewayPreview = null;
  let gatewayOp = null;

  let presetEditing = null;
  let presetOp = null;
  let pendingPresetGatewayFilter = null;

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

  function jsonPre(container, value) {
    container.replaceChildren(node('pre', JSON.stringify(redactSecrets(value), null, 2)));
  }

  function setStatus(id, message, isError = false) {
    const target = el(id);
    if (!target) return;
    target.textContent = message;
    target.dataset.error = isError ? 'true' : 'false';
  }

  function formatError(error) {
    const code = error?.code ? ` · ${error.code}` : '';
    const detail = error?.message && error.message !== 'Операция не подтверждена сервером.' ? ` ${error.message}` : '';
    if (error?.status === 409) {
      return `Конфликт ревизий или дубликат (409${code}).${detail || ' Обновите список и проверьте изменения заново.'}`;
    }
    if (error?.status === 422) {
      return `Ошибка проверки данных (422${code}).${detail || ' Проверьте введённые значения и лимиты шлюза.'}`;
    }
    if (error?.status === 403) {
      return `Операция запрещена (403${code}).${detail}`;
    }
    if (error?.status === 503) {
      return `Сервис временно недоступен (503${code}). Текущие данные в форме сохранены.`;
    }
    return `${error?.message || 'Операция не выполнена.'}${code}`;
  }

  function opKey(slot, payload) {
    const serialized = JSON.stringify(payload);
    if (slot && slot.payload === serialized) return slot;
    return { payload: serialized, key: crypto.randomUUID() };
  }

  async function runMutation(fn) {
    if (!host.isAuthenticated() || host.isMutationPending()) return;
    host.setMutationPending(true);
    try {
      await fn();
    } finally {
      host.setMutationPending(false);
    }
  }

  function formatMinorAmount(minor, currency) {
    const raw = String(minor ?? '').trim();
    const cur = String(currency || '').toUpperCase();
    if (!/^\d+$/.test(raw)) return `${raw || 'н/д'}${cur ? ' ' + cur : ''}`;
    if (cur === 'XTR') return `${raw} XTR`;
    const padded = raw.padStart(3, '0');
    const whole = padded.slice(0, -2);
    const frac = padded.slice(-2);
    const formatted = frac === '00' ? whole : `${whole}.${frac}`;
    return cur === 'RUB' ? `${formatted} ₽ (${raw} minor)` : `${formatted}${cur ? ' ' + cur : ''} (${raw} minor)`;
  }

  function availabilityText(gw) {
    const avail = gw?.availability ?? gw?.deployment_capability ?? (gw?.deployment_available === false ? 'disabled' : 'unavailable');
    return AVAILABILITY_LABELS[avail] ?? String(avail);
  }

  function formatCredentialsStatus(gw) {
    const creds = gw?.masked_credentials ?? gw?.credentials ?? gw?.secret ?? null;
    if (typeof gw?.credentials_status === 'string' && gw.credentials_status.trim()) {
      return `${gw.credentials_status.trim()} (только статус, без секретов)`;
    }
    if (Array.isArray(creds)) {
      if (!creds.length) return 'не настроены';
      return creds.map(c => {
        const name = c?.name ?? c?.key ?? 'реквизит';
        const st = c?.configured === true || c?.available === true ? 'настроен' : c?.configured === false || c?.available === false ? 'не задан' : (c?.status ?? 'скрыт');
        const mask = c?.mask ? ` (${c.mask})` : '';
        return `${name}: ${st}${mask}`;
      }).join('; ');
    }
    if (creds && typeof creds === 'object') {
      const parts = [];
      for (const [k, v] of Object.entries(creds)) {
        if (SECRET_KEY_RE.test(k)) continue;
        if (v && typeof v === 'object') {
          const st = v.configured === true || v.available === true ? 'настроен' : v.configured === false || v.available === false ? 'не задан' : (v.status ?? 'скрыт');
          const mask = v.mask ? ` (${v.mask})` : '';
          parts.push(`${k}: ${st}${mask}`);
        } else if (typeof v === 'boolean') {
          parts.push(`${k}: ${v ? 'настроен' : 'не задан'}`);
        } else if (v !== null && v !== undefined) {
          parts.push(`${k}: ${String(v)}`);
        }
      }
      return parts.length ? parts.join(' · ') + ' (значения скрыты)' : 'настройки скрыты';
    }
    return 'данные не переданы (значения скрыты)';
  }

  /* ==================== A63: FINANCE HUB ==================== */

  function ensureFinanceView() {
    const sec = el('admin-finance');
    if (!sec || financeBuilt) return sec;
    financeBuilt = true;
    const h1 = node('h1', 'Пополнение баланса');
    h1.tabIndex = -1;
    const lead = node('p', 'Платёжные шлюзы, пресеты пополнения и статус ручного начисления', 'lead');
    const notice = node('p', 'Открытие раздела не создаёт счета и не выполняет внешних платёжных операций.', 'notice');
    const grid = node('div', undefined, 'section-grid');

    const gatewaysBtn = node('button', undefined, 'section-card');
    gatewaysBtn.type = 'button';
    gatewaysBtn.dataset.route = 'gateways';
    const gwSpan = node('span');
    gwSpan.append(node('strong', 'Платёжные шлюзы'), node('small', 'Доступность, замаскированные реквизиты, лимиты и переключатели'));
    const gwArrow = node('span', '›');
    gwArrow.setAttribute('aria-hidden', 'true');
    gatewaysBtn.append(gwSpan, gwArrow);
    gatewaysBtn.onclick = () => host.navigateAdmin('gateways');

    const presetsBtn = node('button', undefined, 'section-card');
    presetsBtn.type = 'button';
    presetsBtn.dataset.route = 'presets';
    const prSpan = node('span');
    prSpan.append(node('strong', 'Пресеты пополнения'), node('small', 'Фиксированные суммы, порядок и preview меню пользователя'));
    const prArrow = node('span', '›');
    prArrow.setAttribute('aria-hidden', 'true');
    presetsBtn.append(prSpan, prArrow);
    presetsBtn.onclick = () => host.navigateAdmin('presets');

    const manualCard = node('button', undefined, 'section-card');
    manualCard.type = 'button';
    manualCard.id = 'r119-manual-credit-card';
    manualCard.dataset.route = 'manual-credit';
    manualCard.disabled = false;
    manualCard.onclick = () => host.navigateAdmin('manual-credit');
    const mcSpan = node('span');
    mcSpan.append(
      node('strong', 'Ручное начисление (R1-20 — A69–A72)'),
      node('small', 'Поиск получателя, предпросмотр до/после и подтверждённое промо-начисление.'),
    );
    manualCard.append(mcSpan);

    grid.append(gatewaysBtn, presetsBtn, manualCard);
    sec.replaceChildren(h1, lead, notice, grid);
    return sec;
  }

  function loadFinance() {
    ensureFinanceView();
  }

  /* ==================== A64 & A65: PAYMENT GATEWAYS ==================== */

  function resetGatewayEditor() {
    gatewayCurrent = null;
    gatewayPreview = null;
    gatewayOp = null;
    if (el('r119-gateway-editor')) el('r119-gateway-editor').hidden = true;
    if (el('r119-gw-meta')) el('r119-gw-meta').replaceChildren();
    if (el('r119-gw-reason')) el('r119-gw-reason').value = '';
    if (el('r119-gw-preview-box')) el('r119-gw-preview-box').hidden = true;
    if (el('r119-gw-preview-details')) el('r119-gw-preview-details').replaceChildren();
    if (el('r119-gw-confirm-check')) el('r119-gw-confirm-check').checked = false;
    if (el('r119-gw-confirm-btn')) el('r119-gw-confirm-btn').disabled = true;
  }

  function invalidateGatewayPreview() {
    gatewayPreview = null;
    if (el('r119-gw-preview-box')) el('r119-gw-preview-box').hidden = true;
    if (el('r119-gw-preview-details')) el('r119-gw-preview-details').replaceChildren();
    if (el('r119-gw-confirm-check')) el('r119-gw-confirm-check').checked = false;
    if (el('r119-gw-confirm-btn')) el('r119-gw-confirm-btn').disabled = true;
  }

  function ensureGatewaysView() {
    const sec = el('admin-gateways');
    if (!sec || gatewaysBuilt) return sec;
    gatewaysBuilt = true;

    const h1 = node('h1', 'Платёжные шлюзы');
    h1.tabIndex = -1;
    const lead = node('p', 'Состояние готовности, валюты, замаскированный статус реквизитов и лимиты', 'lead');
    const notice = node('p', 'Открытие и предпросмотр не выполняют внешних вызовов и не отменяют reconciliation существующих платежей.', 'notice');

    const actions = node('div', undefined, 'actions');
    const reloadBtn = node('button', 'Обновить шлюзы');
    reloadBtn.id = 'r119-gateways-reload';
    reloadBtn.type = 'button';
    reloadBtn.onclick = () => void loadGateways();
    const toPresetsBtn = node('button', 'Пресеты пополнения →');
    toPresetsBtn.id = 'r119-gateways-to-presets';
    toPresetsBtn.type = 'button';
    toPresetsBtn.onclick = () => host.navigateAdmin('presets');
    actions.append(reloadBtn, toPresetsBtn);

    const status = node('p', '', 'notice');
    status.id = 'r119-gateways-status';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');

    const list = node('div', undefined, 'r114-list');
    list.id = 'r119-gateways-list';

    const editor = node('section', undefined, 'card');
    editor.id = 'r119-gateway-editor';
    editor.hidden = true;
    const edTitle = node('h2', 'Настройка шлюза');
    edTitle.id = 'r119-gw-editor-title';
    const edMeta = node('div');
    edMeta.id = 'r119-gw-meta';

    const enabledField = node('div', undefined, 'form-field');
    const enabledLabel = node('label');
    const enabledCheck = node('input');
    enabledCheck.type = 'checkbox';
    enabledCheck.id = 'r119-gw-enabled';
    enabledLabel.append(enabledCheck, document.createTextNode(' Шлюз включён в пользовательском меню (enabled)'));
    enabledField.append(enabledLabel);

    const minField = node('div', undefined, 'form-field');
    const minLabel = node('label', 'Минимум (целые minor units)');
    minLabel.htmlFor = 'r119-gw-min';
    const minInput = node('input');
    minInput.id = 'r119-gw-min';
    minInput.type = 'number';
    minInput.min = '1';
    minInput.step = '1';
    minInput.required = true;
    minField.append(minLabel, minInput);

    const maxField = node('div', undefined, 'form-field');
    const maxLabel = node('label', 'Максимум (целые minor units)');
    maxLabel.htmlFor = 'r119-gw-max';
    const maxInput = node('input');
    maxInput.id = 'r119-gw-max';
    maxInput.type = 'number';
    maxInput.min = '1';
    maxInput.step = '1';
    maxInput.required = true;
    maxField.append(maxLabel, maxInput);

    const customField = node('div', undefined, 'form-field');
    const customLabel = node('label');
    const customCheck = node('input');
    customCheck.type = 'checkbox';
    customCheck.id = 'r119-gw-custom';
    customLabel.append(customCheck, document.createTextNode(' Разрешить ввод произвольной суммы (custom_enabled)'));
    customField.append(customLabel);

    const reasonField = node('div', undefined, 'form-field');
    const reasonLabel = node('label', 'Причина изменения (обязательно)');
    reasonLabel.htmlFor = 'r119-gw-reason';
    const reasonInput = node('input');
    reasonInput.id = 'r119-gw-reason';
    reasonInput.maxLength = 200;
    reasonInput.required = true;
    reasonField.append(reasonLabel, reasonInput);

    for (const inp of [enabledCheck, minInput, maxInput, customCheck, reasonInput]) {
      inp.addEventListener('input', invalidateGatewayPreview);
      inp.addEventListener('change', invalidateGatewayPreview);
    }

    const edActions = node('div', undefined, 'actions');
    const previewBtn = node('button', 'Предпросмотр изменений', 'primary');
    previewBtn.id = 'r119-gw-preview-btn';
    previewBtn.type = 'button';
    previewBtn.onclick = () => void previewGatewayChange();
    const cancelBtn = node('button', 'Отмена');
    cancelBtn.id = 'r119-gw-cancel-btn';
    cancelBtn.type = 'button';
    cancelBtn.onclick = () => {
      resetGatewayEditor();
      setStatus('r119-gateways-status', 'Редактирование шлюза отменено.');
    };
    edActions.append(previewBtn, cancelBtn);

    const previewBox = node('div', undefined, 'r114-preview-box');
    previewBox.id = 'r119-gw-preview-box';
    previewBox.hidden = true;
    const previewHead = node('h3', 'Предпросмотр diff шлюза');
    const previewDetails = node('div');
    previewDetails.id = 'r119-gw-preview-details';
    const confirmLabel = node('label');
    const confirmCheck = node('input');
    confirmCheck.type = 'checkbox';
    confirmCheck.id = 'r119-gw-confirm-check';
    confirmLabel.append(confirmCheck, document.createTextNode(' Подтверждаю сохранение показанных параметров шлюза'));
    const confirmActions = node('div', undefined, 'actions');
    const confirmBtn = node('button', 'Сохранить изменения шлюза', 'primary');
    confirmBtn.id = 'r119-gw-confirm-btn';
    confirmBtn.type = 'button';
    confirmBtn.disabled = true;
    confirmCheck.onchange = () => {
      confirmBtn.disabled = !confirmCheck.checked || !gatewayPreview;
    };
    confirmBtn.onclick = () => void saveGatewayChange();
    confirmActions.append(confirmBtn);
    previewBox.append(previewHead, previewDetails, confirmLabel, confirmActions);

    editor.append(edTitle, edMeta, enabledField, minField, maxField, customField, reasonField, edActions, previewBox);
    sec.replaceChildren(h1, lead, notice, actions, status, list, editor);
    return sec;
  }

  function renderGatewayCard(gw) {
    const card = node('article', undefined, 'card r114-item-card');
    card.dataset.gatewayId = gw.id;
    const title = gw.display_name ? `${gw.display_name} (${gw.id})` : String(gw.id);
    card.append(node('h2', title));
    card.append(node('p', `Доступность: ${availabilityText(gw)} · UI-переключатель: ${gw.enabled ? 'Включён' : 'Отключён'}`));
    card.append(node('p', `Валюта: ${gw.currency || 'н/д'} · Ревизия: ${gw.revision ?? '0'}`));
    card.append(node('p', `Лимиты: от ${formatMinorAmount(gw.minimum_minor, gw.currency)} до ${formatMinorAmount(gw.maximum_minor, gw.currency)} · Своя сумма: ${gw.custom_enabled ? 'Да' : 'Нет'}`));
    card.append(node('p', `Реквизиты: ${formatCredentialsStatus(gw)}`, 'muted'));
    if (gw.last_check) {
      card.append(node('p', `Последняя проверка: ${gw.last_check}`, 'muted'));
    }
    if (gw.reason) {
      card.append(node('p', `Примечание: ${gw.reason}`, 'muted'));
    }
    const actions = node('div', undefined, 'actions');
    const editBtn = node('button', 'Настроить шлюз');
    editBtn.type = 'button';
    editBtn.dataset.action = 'edit-gateway';
    editBtn.dataset.gatewayId = gw.id;
    editBtn.onclick = () => void openGatewayEditor(gw.id);
    const presetsBtn = node('button', 'Пресеты →');
    presetsBtn.type = 'button';
    presetsBtn.onclick = () => {
      pendingPresetGatewayFilter = gw.id;
      host.navigateAdmin('presets');
    };
    actions.append(editBtn, presetsBtn);
    card.append(actions);
    return card;
  }

  async function loadGateways() {
    ensureGatewaysView();
    if (!host.isAuthenticated()) {
      setStatus('r119-gateways-status', 'Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++gatewaysSeq;
    setStatus('r119-gateways-status', 'Загрузка платёжных шлюзов…');
    try {
      const data = await host.adminRequest('/api/v1/admin/payment-gateways?limit=50');
      if (seq !== gatewaysSeq || !host.isAuthenticated() || host.getRoute() !== 'gateways') return;
      const items = data.items ?? data.gateways ?? (Array.isArray(data) ? data : []);
      gatewaysCache = items;
      const list = el('r119-gateways-list');
      list.replaceChildren();
      if (!items.length) {
        list.append(node('p', 'Платёжные шлюзы не найдены.', 'muted'));
      } else {
        for (const gw of items) list.append(renderGatewayCard(gw));
      }
      setStatus('r119-gateways-status', 'Платёжные шлюзы загружены. Настройки секретов скрыты; внешние запросы не выполнялись.');
    } catch (error) {
      if (seq === gatewaysSeq && host.isAuthenticated()) {
        setStatus('r119-gateways-status', formatError(error), true);
      }
    }
  }

  async function openGatewayEditor(gatewayId) {
    ensureGatewaysView();
    if (!host.isAuthenticated()) return;
    const seq = ++gatewaysSeq;
    setStatus('r119-gateways-status', `Загрузка настроек шлюза ${gatewayId}…`);
    try {
      const gw = await host.adminRequest('/api/v1/admin/payment-gateways/' + encodeURIComponent(gatewayId));
      if (seq !== gatewaysSeq || !host.isAuthenticated()) return;
      gatewayCurrent = gw;
      invalidateGatewayPreview();
      el('r119-gw-editor-title').textContent = `Настройка шлюза: ${gw.display_name ? `${gw.display_name} (${gw.id})` : gw.id}`;
      const meta = el('r119-gw-meta');
      meta.replaceChildren(
        node('p', `ID: ${gw.id} · Валюта (только чтение): ${gw.currency || 'н/д'} · Ревизия: ${gw.revision ?? '0'}`),
        node('p', `Фактическая доступность (только чтение): ${availabilityText(gw)}`),
        node('p', `Реквизиты: ${formatCredentialsStatus(gw)}`, 'muted'),
        node('p', 'Отключение шлюза закрывает только новые счета; callbacks и reconciliation уже созданных счетов продолжают работать.', 'muted'),
      );
      if (gw.last_check) meta.append(node('p', `Последняя проверка: ${gw.last_check}`, 'muted'));

      el('r119-gw-enabled').checked = Boolean(gw.enabled);
      el('r119-gw-min').value = String(gw.minimum_minor ?? 1);
      el('r119-gw-max').value = String(gw.maximum_minor ?? 1);
      el('r119-gw-custom').checked = Boolean(gw.custom_enabled);
      el('r119-gw-reason').value = '';
      el('r119-gateway-editor').hidden = false;
      el('r119-gw-reason').focus();
      setStatus('r119-gateways-status', 'Укажите причину и выполните предпросмотр перед сохранением.');
    } catch (error) {
      if (seq === gatewaysSeq && host.isAuthenticated()) {
        setStatus('r119-gateways-status', formatError(error), true);
      }
    }
  }

  function readGatewayDraft() {
    const minStr = el('r119-gw-min').value.trim();
    const maxStr = el('r119-gw-max').value.trim();
    const reason = el('r119-gw-reason').value.trim();
    if (!/^[1-9]\d*$/.test(minStr) || !/^[1-9]\d*$/.test(maxStr)) {
      return { error: 'Минимум и максимум должны быть положительными целыми числами (minor units).' };
    }
    const minimum_minor = Number(minStr);
    const maximum_minor = Number(maxStr);
    if (!Number.isSafeInteger(minimum_minor) || !Number.isSafeInteger(maximum_minor) || maximum_minor < minimum_minor) {
      return { error: 'Максимум должен быть целым числом не меньше минимума.' };
    }
    if (!reason) {
      return { error: 'Укажите причину изменения шлюза.' };
    }
    return {
      payload: {
        expected_revision: String(gatewayCurrent.revision ?? '0'),
        enabled: el('r119-gw-enabled').checked,
        minimum_minor,
        maximum_minor,
        custom_enabled: el('r119-gw-custom').checked,
        reason,
      },
    };
  }

  async function previewGatewayChange() {
    if (!gatewayCurrent) return;
    const parsed = readGatewayDraft();
    if (parsed.error) {
      setStatus('r119-gateways-status', parsed.error, true);
      return;
    }
    await runMutation(async () => {
      setStatus('r119-gateways-status', 'Выполняется предпросмотр изменений шлюза…');
      try {
        const res = await host.adminRequest(
          '/api/v1/admin/payment-gateways/' + encodeURIComponent(gatewayCurrent.id) + '/preview',
          { method: 'POST', body: JSON.stringify(parsed.payload) },
        );
        if (!host.isAuthenticated()) return;
        gatewayPreview = { res, payload: parsed.payload };
        const details = el('r119-gw-preview-details');
        details.replaceChildren();
        if (res.message) details.append(node('p', res.message, 'notice'));
        jsonPre(details, res);
        el('r119-gw-confirm-check').checked = false;
        el('r119-gw-confirm-btn').disabled = true;
        el('r119-gw-preview-box').hidden = false;
        setStatus('r119-gateways-status', 'Предпросмотр шлюза готов (внешних вызовов не выполнялось). Подтвердите сохранение.');
      } catch (error) {
        if (host.isAuthenticated()) setStatus('r119-gateways-status', formatError(error), true);
      }
    });
  }

  async function saveGatewayChange() {
    if (!gatewayCurrent || !gatewayPreview || !el('r119-gw-confirm-check').checked) return;
    const payload = gatewayPreview.payload;
    gatewayOp = opKey(gatewayOp, { gw: gatewayCurrent.id, ...payload });
    const currentOp = gatewayOp;
    await runMutation(async () => {
      setStatus('r119-gateways-status', 'Сохранение настроек шлюза…');
      try {
        const updated = await host.adminRequest(
          '/api/v1/admin/payment-gateways/' + encodeURIComponent(gatewayCurrent.id),
          {
            method: 'PUT',
            headers: { 'Idempotency-Key': currentOp.key },
            body: JSON.stringify(payload),
          },
        );
        if (!host.isAuthenticated()) return;
        gatewayOp = null;
        resetGatewayEditor();
        await loadGateways();
        setStatus('r119-gateways-status', `Настройки шлюза ${updated.id ?? ''} сохранены (ревизия ${updated.revision ?? ''}).`);
      } catch (error) {
        if (host.isAuthenticated()) setStatus('r119-gateways-status', formatError(error), true);
      }
    });
  }

  /* ==================== A66, A67 & A68: PRESETS & USER MENU PREVIEW ==================== */

  function resetPresetEditor() {
    presetEditing = null;
    presetOp = null;
    pendingPresetGatewayFilter = null;
    if (el('r119-preset-editor')) el('r119-preset-editor').hidden = true;
    if (el('r119-preset-amount')) el('r119-preset-amount').value = '';
    if (el('r119-preset-order')) el('r119-preset-order').value = '0';
    if (el('r119-preset-active')) el('r119-preset-active').checked = true;
    if (el('r119-preset-reason')) el('r119-preset-reason').value = '';
    if (el('r119-preset-confirm-check')) el('r119-preset-confirm-check').checked = false;
    if (el('r119-preset-save-btn')) el('r119-preset-save-btn').disabled = true;
  }

  function findGateway(gatewayId) {
    return gatewaysCache.find(g => g.id === gatewayId) ?? null;
  }

  function syncPresetGatewayConstraints() {
    const gwSelect = el('r119-preset-gateway');
    const curInput = el('r119-preset-currency');
    const hint = el('r119-preset-limits-hint');
    if (!gwSelect || !curInput || !hint) return;
    const gw = findGateway(gwSelect.value);
    if (!gw) {
      curInput.value = '';
      hint.textContent = 'Выберите шлюз для проверки допустимого диапазона и валюты.';
      return;
    }
    curInput.value = gw.currency || '';
    hint.textContent = `Валюта шлюза: ${gw.currency}. Допустимый диапазон minor_amount: ${gw.minimum_minor}..${gw.maximum_minor}.`;
  }

  function ensurePresetsView() {
    const sec = el('admin-presets');
    if (!sec || presetsBuilt) return sec;
    presetsBuilt = true;

    const h1 = node('h1', 'Пресеты пополнения');
    h1.tabIndex = -1;
    const lead = node('p', 'Пресеты сумм в минимальных единицах (minor units) и предпросмотр пользовательского меню', 'lead');
    const notice = node('p', 'Изменение и предпросмотр пресетов не создают счета и не меняют существующие платежи.', 'notice');

    const toolbar = node('div', undefined, 'r114-toolbar');
    const filterField = node('div', undefined, 'form-field');
    const filterLabel = node('label', 'Фильтр по шлюзу');
    filterLabel.htmlFor = 'r119-presets-gateway-filter';
    const filterSelect = node('select');
    filterSelect.id = 'r119-presets-gateway-filter';
    filterSelect.append(new Option('Все шлюзы', ''));
    filterSelect.onchange = () => void loadPresets();
    filterField.append(filterLabel, filterSelect);

    const actions = node('div', undefined, 'actions');
    const reloadBtn = node('button', 'Обновить пресеты');
    reloadBtn.id = 'r119-presets-reload';
    reloadBtn.type = 'button';
    reloadBtn.onclick = () => void loadPresets();
    const addBtn = node('button', '+ Добавить пресет');
    addBtn.id = 'r119-preset-new';
    addBtn.type = 'button';
    addBtn.onclick = () => openPresetEditor(null);
    const previewMenuBtn = node('button', 'Preview пользовательского меню', 'primary');
    previewMenuBtn.id = 'r119-topup-preview-btn';
    previewMenuBtn.type = 'button';
    previewMenuBtn.onclick = () => void loadTopupMenuPreview();
    actions.append(reloadBtn, addBtn, previewMenuBtn);
    toolbar.append(filterField, actions);

    const status = node('p', '', 'notice');
    status.id = 'r119-presets-status';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');

    const list = node('div', undefined, 'r114-list');
    list.id = 'r119-presets-list';

    const editor = node('section', undefined, 'card');
    editor.id = 'r119-preset-editor';
    editor.hidden = true;
    const edTitle = node('h2', 'Редактор пресета');
    edTitle.id = 'r119-preset-editor-title';

    const gwField = node('div', undefined, 'form-field');
    const gwLabel = node('label', 'Шлюз (gateway_id)');
    gwLabel.htmlFor = 'r119-preset-gateway';
    const gwSelect = node('select');
    gwSelect.id = 'r119-preset-gateway';
    gwSelect.onchange = syncPresetGatewayConstraints;
    gwField.append(gwLabel, gwSelect);

    const curField = node('div', undefined, 'form-field');
    const curLabel = node('label', 'Валюта (определяется шлюзом)');
    curLabel.htmlFor = 'r119-preset-currency';
    const curInput = node('input');
    curInput.id = 'r119-preset-currency';
    curInput.readOnly = true;
    curField.append(curLabel, curInput);

    const amtField = node('div', undefined, 'form-field');
    const amtLabel = node('label', 'Сумма в минимальных единицах (minor_amount, целое > 0)');
    amtLabel.htmlFor = 'r119-preset-amount';
    const amtInput = node('input');
    amtInput.id = 'r119-preset-amount';
    amtInput.type = 'text';
    amtInput.inputMode = 'numeric';
    amtInput.required = true;
    const amtHint = node('small', '', 'muted');
    amtHint.id = 'r119-preset-limits-hint';
    amtField.append(amtLabel, amtInput, amtHint);

    const orderField = node('div', undefined, 'form-field');
    const orderLabel = node('label', 'Порядок отображения (order, 0..9999)');
    orderLabel.htmlFor = 'r119-preset-order';
    const orderInput = node('input');
    orderInput.id = 'r119-preset-order';
    orderInput.type = 'number';
    orderInput.min = '0';
    orderInput.max = '9999';
    orderInput.step = '1';
    orderInput.value = '0';
    orderInput.required = true;
    orderField.append(orderLabel, orderInput);

    const activeField = node('div', undefined, 'form-field');
    const activeLabel = node('label');
    const activeCheck = node('input');
    activeCheck.type = 'checkbox';
    activeCheck.id = 'r119-preset-active';
    activeCheck.checked = true;
    activeLabel.append(activeCheck, document.createTextNode(' Активен в меню пользователя (active)'));
    activeField.append(activeLabel);

    const reasonField = node('div', undefined, 'form-field');
    const reasonLabel = node('label', 'Причина изменения (обязательно)');
    reasonLabel.htmlFor = 'r119-preset-reason';
    const reasonInput = node('input');
    reasonInput.id = 'r119-preset-reason';
    reasonInput.maxLength = 200;
    reasonInput.required = true;
    reasonField.append(reasonLabel, reasonInput);

    const confirmLabel = node('label');
    const confirmCheck = node('input');
    confirmCheck.type = 'checkbox';
    confirmCheck.id = 'r119-preset-confirm-check';
    confirmLabel.append(confirmCheck, document.createTextNode(' Подтверждаю сохранение пресета (существующие счета не изменяются)'));

    const edActions = node('div', undefined, 'actions');
    const saveBtn = node('button', 'Сохранить пресет', 'primary');
    saveBtn.id = 'r119-preset-save-btn';
    saveBtn.type = 'button';
    saveBtn.disabled = true;
    confirmCheck.onchange = () => {
      saveBtn.disabled = !confirmCheck.checked;
    };
    saveBtn.onclick = () => void savePreset();
    const cancelBtn = node('button', 'Отмена');
    cancelBtn.id = 'r119-preset-cancel-btn';
    cancelBtn.type = 'button';
    cancelBtn.onclick = () => {
      resetPresetEditor();
      setStatus('r119-presets-status', 'Редактирование пресета отменено.');
    };
    edActions.append(saveBtn, cancelBtn);
    editor.append(edTitle, gwField, curField, amtField, orderField, activeField, reasonField, confirmLabel, edActions);

    const menuPreviewBox = node('section', undefined, 'r114-preview-box');
    menuPreviewBox.id = 'r119-topup-preview-box';
    menuPreviewBox.hidden = true;
    const mpTitle = node('h2', 'Preview пользовательского меню пополнения');
    const mpBody = node('div');
    mpBody.id = 'r119-topup-preview-body';
    menuPreviewBox.append(mpTitle, mpBody);

    sec.replaceChildren(h1, lead, notice, toolbar, status, list, editor, menuPreviewBox);
    return sec;
  }

  function populateGatewaySelects(selectedFilter) {
    const filterSel = el('r119-presets-gateway-filter');
    const edSel = el('r119-preset-gateway');
    const currentFilter = selectedFilter !== undefined ? selectedFilter : (filterSel?.value ?? '');
    if (filterSel) {
      filterSel.replaceChildren(new Option('Все шлюзы', ''));
      for (const gw of gatewaysCache) {
        filterSel.append(new Option(`${gw.display_name || gw.id} (${gw.id} · ${gw.currency})`, gw.id));
      }
      filterSel.value = currentFilter;
    }
    if (edSel) {
      const prev = edSel.value;
      edSel.replaceChildren();
      for (const gw of gatewaysCache) {
        edSel.append(new Option(`${gw.display_name || gw.id} (${gw.id} · ${gw.currency})`, gw.id));
      }
      if (prev && gatewaysCache.some(g => g.id === prev)) edSel.value = prev;
      else if (currentFilter && gatewaysCache.some(g => g.id === currentFilter)) edSel.value = currentFilter;
    }
  }

  function renderPresetCard(p) {
    const card = node('article', undefined, 'card r114-item-card');
    card.dataset.presetId = p.id;
    const minor = p.amount_minor ?? p.minor_amount ?? p.amount;
    const order = p.position ?? p.order ?? 0;
    const active = p.enabled ?? p.active ?? false;
    card.append(node('h2', `${formatMinorAmount(minor, p.currency)} · ${p.gateway_id}`));
    card.append(node('p', `Статус: ${active ? 'Активен' : 'Отключён'} · Порядок: ${order} · Ревизия: ${p.revision ?? '1'}`));
    card.append(node('p', `ID: ${p.id}`, 'muted'));
    const actions = node('div', undefined, 'actions');
    const editBtn = node('button', 'Редактировать');
    editBtn.type = 'button';
    editBtn.onclick = () => openPresetEditor(p);
    actions.append(editBtn);
    card.append(actions);
    return card;
  }

  function openPresetEditor(preset) {
    ensurePresetsView();
    if (!gatewaysCache.length) {
      setStatus('r119-presets-status', 'Сначала загрузите список платёжных шлюзов.', true);
      return;
    }
    presetEditing = preset;
    presetOp = null;
    const gwSelect = el('r119-preset-gateway');
    if (preset) {
      el('r119-preset-editor-title').textContent = `Редактирование пресета (${preset.id})`;
      gwSelect.value = preset.gateway_id;
      gwSelect.disabled = true;
      el('r119-preset-amount').value = String(preset.amount_minor ?? preset.minor_amount ?? preset.amount ?? '');
      el('r119-preset-order').value = String(preset.position ?? preset.order ?? 0);
      el('r119-preset-active').checked = Boolean(preset.enabled ?? preset.active ?? true);
    } else {
      el('r119-preset-editor-title').textContent = 'Новый пресет пополнения';
      gwSelect.disabled = false;
      const filterVal = el('r119-presets-gateway-filter')?.value;
      if (filterVal) gwSelect.value = filterVal;
      el('r119-preset-amount').value = '';
      el('r119-preset-order').value = '0';
      el('r119-preset-active').checked = true;
    }
    syncPresetGatewayConstraints();
    el('r119-preset-reason').value = '';
    el('r119-preset-confirm-check').checked = false;
    el('r119-preset-save-btn').disabled = true;
    el('r119-preset-editor').hidden = false;
    el('r119-preset-amount').focus();
  }

  function readPresetDraft() {
    const gateway_id = el('r119-preset-gateway').value;
    const gw = findGateway(gateway_id);
    if (!gw) return { error: 'Выберите существующий платёжный шлюз.' };
    const currency = gw.currency;
    const amtRaw = el('r119-preset-amount').value.trim();
    if (!/^[1-9]\d*$/.test(amtRaw)) {
      return { error: 'Сумма пресета (minor_amount) должна быть положительным целым числом без дробной части.' };
    }
    const amount_minor = Number(amtRaw);
    if (!Number.isSafeInteger(amount_minor) || amount_minor <= 0) {
      return { error: 'Некорректное целое значение minor_amount.' };
    }
    if (gw.minimum_minor !== undefined && gw.maximum_minor !== undefined) {
      if (amount_minor < Number(gw.minimum_minor) || amount_minor > Number(gw.maximum_minor)) {
        return { error: `Сумма ${amount_minor} вне допустимого диапазона шлюза (${gw.minimum_minor}..${gw.maximum_minor}).` };
      }
    }
    const orderRaw = el('r119-preset-order').value.trim();
    if (!/^\d+$/.test(orderRaw)) {
      return { error: 'Порядок отображения должен быть целым числом от 0 до 9999.' };
    }
    const position = Number(orderRaw);
    if (!Number.isSafeInteger(position) || position < 0 || position > 9999) {
      return { error: 'Порядок отображения должен быть в диапазоне 0..9999.' };
    }
    const reason = el('r119-preset-reason').value.trim();
    if (!reason) {
      return { error: 'Укажите причину изменения пресета.' };
    }
    const enabled = el('r119-preset-active').checked;
    const presetPayload = {
      ...(presetEditing?.id ? { id: presetEditing.id } : {}),
      gateway_id,
      amount_minor,
      currency,
      enabled,
      position,
    };
    return {
      payload: {
        preset: presetPayload,
        expected_revision: String(presetEditing?.revision ?? '0'),
        reason,
      },
    };
  }

  async function savePreset() {
    if (!el('r119-preset-confirm-check').checked) return;
    const parsed = readPresetDraft();
    if (parsed.error) {
      setStatus('r119-presets-status', parsed.error, true);
      return;
    }
    presetOp = opKey(presetOp, parsed.payload);
    const currentOp = presetOp;
    await runMutation(async () => {
      setStatus('r119-presets-status', 'Сохранение пресета…');
      try {
        await host.adminRequest('/api/v1/admin/presets', {
          method: 'POST',
          headers: { 'Idempotency-Key': currentOp.key },
          body: JSON.stringify(parsed.payload),
        });
        if (!host.isAuthenticated()) return;
        presetOp = null;
        resetPresetEditor();
        await loadPresets();
        setStatus('r119-presets-status', 'Пресет сохранён (существующие счета не изменены).');
      } catch (error) {
        if (host.isAuthenticated()) setStatus('r119-presets-status', formatError(error), true);
      }
    });
  }

  async function loadPresets(opts) {
    ensurePresetsView();
    if (!host.isAuthenticated()) {
      setStatus('r119-presets-status', 'Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++presetsSeq;
    setStatus('r119-presets-status', 'Загрузка пресетов…');
    try {
      const gwData = await host.adminRequest('/api/v1/admin/payment-gateways?limit=50');
      if (seq !== presetsSeq || !host.isAuthenticated() || host.getRoute() !== 'presets') return;
      gatewaysCache = gwData.items ?? gwData.gateways ?? (Array.isArray(gwData) ? gwData : []);
      const requestedFilter = opts?.gatewayId ?? pendingPresetGatewayFilter ?? undefined;
      pendingPresetGatewayFilter = null;
      populateGatewaySelects(requestedFilter);

      const gwFilter = el('r119-presets-gateway-filter')?.value ?? '';
      const qs = new URLSearchParams({ limit: '50' });
      if (gwFilter) qs.set('gateway_id', gwFilter);
      const data = await host.adminRequest('/api/v1/admin/presets?' + qs);
      if (seq !== presetsSeq || !host.isAuthenticated() || host.getRoute() !== 'presets') return;

      const items = data.items ?? data.presets ?? (Array.isArray(data) ? data : []);
      const list = el('r119-presets-list');
      list.replaceChildren();
      if (!items.length) {
        list.append(node('p', 'Пресеты для выбранного фильтра пока не заданы.', 'muted'));
      } else {
        for (const p of items) list.append(renderPresetCard(p));
      }
      setStatus('r119-presets-status', 'Пресеты загружены.');
    } catch (error) {
      if (seq === presetsSeq && host.isAuthenticated()) {
        setStatus('r119-presets-status', formatError(error), true);
      }
    }
  }

  async function loadTopupMenuPreview() {
    ensurePresetsView();
    if (!host.isAuthenticated()) return;
    await runMutation(async () => {
      setStatus('r119-presets-status', 'Формирование preview пользовательского меню…');
      try {
        const res = await host.adminRequest('/api/v1/admin/topup-preview', {
          method: 'POST',
          body: JSON.stringify({}),
        });
        if (!host.isAuthenticated()) return;
        const body = el('r119-topup-preview-body');
        body.replaceChildren();
        const menu = res?.menu ?? res ?? {};
        const gateways = menu.gateways ?? [];
        const presets = menu.presets ?? [];
        const readyGateways = gateways.filter(g => g.enabled !== false && (g.availability ? g.availability === 'ready' : g.deployment_available !== false));

        body.append(node('p', 'Симуляция меню пользователя (создание счетов: 0, внешние вызовы: 0).', 'muted'));
        if (menu.message || !readyGateways.length) {
          body.append(node('p', menu.message || ZERO_GATEWAYS_MESSAGE, 'notice'));
        } else {
          for (const gw of readyGateways) {
            const gwCard = node('div', undefined, 'card');
            gwCard.append(node('h3', `${gw.display_name || gw.id} (${gw.currency})`));
            const gwPresets = presets.filter(p => p.gateway_id === gw.id && (p.enabled ?? p.active ?? true));
            if (!gwPresets.length) {
              gwCard.append(node('p', 'Активных пресетов нет.', 'muted'));
            } else {
              const ul = node('ul');
              for (const p of gwPresets) {
                const minor = p.amount_minor ?? p.minor_amount ?? p.amount;
                ul.append(node('li', `${formatMinorAmount(minor, p.currency || gw.currency)}`));
              }
              gwCard.append(ul);
            }
            if (gw.custom_enabled) {
              gwCard.append(node('p', `Своя сумма: от ${formatMinorAmount(gw.minimum_minor, gw.currency)} до ${formatMinorAmount(gw.maximum_minor, gw.currency)}`, 'muted'));
            }
            body.append(gwCard);
          }
        }
        if (res?.diff) {
          const diffTitle = node('h3', 'Изменения ревизий (diff)');
          const diffPre = node('div');
          jsonPre(diffPre, res.diff);
          body.append(diffTitle, diffPre);
        }
        el('r119-topup-preview-box').hidden = false;
        setStatus('r119-presets-status', 'Preview пользовательского меню сформирован (без создания счетов).');
      } catch (error) {
        if (host.isAuthenticated()) setStatus('r119-presets-status', formatError(error), true);
      }
    });
  }

  function reset() {
    gatewaysSeq++;
    presetsSeq++;
    gatewaysCache = [];
    resetGatewayEditor();
    resetPresetEditor();
    if (el('r119-gateways-list')) el('r119-gateways-list').replaceChildren();
    if (el('r119-gateways-status')) el('r119-gateways-status').textContent = '';
    if (el('r119-presets-list')) el('r119-presets-list').replaceChildren();
    if (el('r119-presets-status')) el('r119-presets-status').textContent = '';
    if (el('r119-topup-preview-box')) el('r119-topup-preview-box').hidden = true;
    if (el('r119-topup-preview-body')) el('r119-topup-preview-body').replaceChildren();
  }

  window.R119Gateways = { loadFinance, loadGateways, loadPresets, reset };
})();
