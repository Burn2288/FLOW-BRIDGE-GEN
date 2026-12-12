/* R1-20: Admin Manual Credit Target Lookup (A69), Credit Form & Server Preview (A70), Confirm & Receipt (A71), Audit History (A72). */
'use strict';
(() => {
  const SECRET_KEY_RE = /^(secret|secret_value|api_key|access_token|refresh_token|token|password|_private|authorization|credentials|raw_sql|init_data|initdata|launch_url)$/i;
  const MAX_TELEGRAM_ID = 4503599627370495n; // < 2^52
  const MIN_REASON_LEN = 5;
  const MAX_REASON_LEN = 500;
  const MAX_MANUAL_AMOUNT = 100000;
  const FIXED_UNIT = 'darkflow_token';

  let customHost = null;
  let mountContainer = null;
  let shellBuilt = false;

  let loadSeq = 0;
  let resolveSeq = 0;
  let auditSeq = 0;

  let selectedTarget = null;
  let previewData = null;
  let previewOp = null;
  let confirmOp = null;
  let auditCursor = null;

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

  function isAuthenticated() {
    const h = host();
    if (!h) return false;
    return typeof h.isAuthenticated === 'function' ? h.isAuthenticated() : true;
  }

  function setStatus(id, message, isError = false) {
    const target = el(id);
    if (!target) return;
    target.textContent = message;
    target.dataset.error = isError ? 'true' : 'false';
  }

  function opKey(slot, payload) {
    const serialized = JSON.stringify(payload);
    if (slot && slot.payload === serialized) return slot;
    return { payload: serialized, key: crypto.randomUUID() };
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

  function formatError(error) {
    const code = error?.code ? ` · ${error.code}` : '';
    if (error?.status === 401 || error?.status === 403) {
      return `Доступ недоступен или отозван (${error.status}${code}). Войдите заново через Telegram.`;
    }
    if (error?.code === 'TARGET_NOT_FOUND') {
      return `Получатель не найден (404${code}). Новые аккаунты поиском не создаются.`;
    }
    if (error?.code === 'TARGET_AMBIGUOUS') {
      return `Найдено несколько аккаунтов с этим @username (409${code}). Введите точный числовой Telegram ID.`;
    }
    if (error?.code === 'TARGET_CHANGED') {
      return `Данные получателя изменились (409${code}). Повторите поиск аккаунта перед начислением.`;
    }
    if (error?.code === 'PREVIEW_STALE' || error?.code === 'PREVIEW_EXPIRED') {
      return `Предпросмотр устарел или истёк (409${code}). Запросите новый расчёт preview.`;
    }
    if (error?.status === 409) {
      return `Конфликт ревизий или состояния (409${code}). Обновите данные получателя и повторите предпросмотр.`;
    }
    if (error?.status === 422) {
      return `Ошибка проверки данных (422${code}). Проверьте корректность ID, суммы (1..100000) и причины.`;
    }
    if (error?.status === 503) {
      return `Сервис временно недоступен (503${code}). Параметры и ключ повторной отправки сохранены.`;
    }
    return `${error?.message || 'Операция не выполнена.'}${code}`;
  }

  function handleRevokeIfNeeded(error) {
    if (error?.status === 401 || (error?.status === 403 && !['MANUAL_CREDIT_DISABLED', 'FEATURE_DISABLED'].includes(error?.code))) {
      clearSensitiveState('Доступ недоступен или отозван. Войдите заново через Telegram.', true);
      return true;
    }
    return false;
  }

  function normalizeTarget(raw, selectorKind, selectorValue) {
    const data = raw?.data ?? raw ?? {};
    const balances = data.mode_balances ?? data.balances ?? {};
    const live = balances.live ?? {
      available: data.live_available ?? data.available ?? '0',
      reserved: data.live_reserved ?? data.reserved ?? '0',
    };
    const demo = balances.demo ?? {
      available: data.demo_available ?? '0',
      reserved: data.demo_reserved ?? '0',
    };
    return {
      target_user_id: String(data.target_user_id ?? data.user_id ?? ''),
      telegram_id: String(data.telegram_id ?? ''),
      username: data.username ? String(data.username).replace(/^@/, '') : null,
      wallet_revision: String(data.wallet_revision ?? data.expected_revision ?? data.revision ?? '0'),
      selector_kind: selectorKind,
      selector_value: selectorValue,
      mode_balances: {
        live: { available: String(live.available ?? '0'), reserved: String(live.reserved ?? '0') },
        demo: { available: String(demo.available ?? '0'), reserved: String(demo.reserved ?? '0') },
      },
    };
  }

  function normalizePreview(raw) {
    const data = raw?.data ?? raw ?? {};
    const p = data.preview ?? data;
    const before = data.before ?? p.before ?? {};
    const after = data.after ?? p.after ?? {};
    return {
      preview_id: String(p.preview_id ?? p.id ?? data.preview_id ?? ''),
      fingerprint: String(p.fingerprint ?? data.fingerprint ?? ''),
      expected_revision: String(p.expected_revision ?? data.expected_revision ?? selectedTarget?.wallet_revision ?? '0'),
      target_user_id: String(data.target_user_id ?? p.target_user_id ?? selectedTarget?.target_user_id ?? ''),
      target_telegram_id: String(data.target_telegram_id ?? p.target_telegram_id ?? selectedTarget?.telegram_id ?? ''),
      mode: String(p.mode ?? data.mode ?? 'live'),
      amount: String(data.amount ?? p.amount ?? ''),
      unit: String(data.unit ?? p.unit ?? FIXED_UNIT),
      reason: String(p.reason ?? data.reason ?? ''),
      funding_origin: String(p.funding_origin ?? data.funding_origin ?? 'PROMOTIONAL'),
      source_kind: String(p.source_kind ?? data.source_kind ?? 'MANUAL'),
      referral_eligibility: String(p.referral_eligibility ?? data.referral_eligibility ?? 'INELIGIBLE'),
      expires_at: p.expires_at ?? data.expires_at ?? null,
      before: {
        available: String(before.available ?? p.before_available ?? '0'),
        reserved: String(before.reserved ?? p.before_reserved ?? '0'),
      },
      after: {
        available: String(after.available ?? p.projected_after_available ?? p.after_available ?? '0'),
        reserved: String(after.reserved ?? p.projected_after_reserved ?? p.after_reserved ?? '0'),
      },
    };
  }

  function formatNoticeStatus(receipt) {
    const notif = receipt?.notification ?? {};
    const state = String(
      receipt?.notice_status ??
      receipt?.notification_status ??
      notif?.state ??
      notif?.status ??
      'queued',
    ).toLowerCase();
    const errCode = receipt?.notification_error ?? notif?.last_error ?? null;
    if (state === 'sent' || state === 'delivered') {
      return 'Уведомление пользователю доставлено.';
    }
    if (state === 'queued' || state === 'pending' || state === 'sending' || state === 'retry_wait') {
      return `Уведомление пользователю поставлено в очередь (${state}) и будет отправлено отдельно от зачисления.`;
    }
    if (state === 'failed' || state === 'unavailable' || state === 'delivery_unavailable' || state === 'suppressed') {
      return `Начисление подтверждено и сохранено, но отправка уведомления пользователю недоступна (${state}${errCode ? ': ' + errCode : ''}).`;
    }
    return `Статус уведомления пользователю: ${state}.`;
  }

  function invalidatePreview() {
    previewData = null;
    confirmOp = null;
    if (el('r120-preview-box')) el('r120-preview-box').hidden = true;
    if (el('r120-preview-details')) el('r120-preview-details').replaceChildren();
    if (el('r120-confirm-check')) el('r120-confirm-check').checked = false;
    if (el('r120-confirm-btn')) el('r120-confirm-btn').disabled = true;
  }

  function clearReceipt() {
    if (el('r120-receipt-box')) el('r120-receipt-box').hidden = true;
    if (el('r120-receipt-details')) el('r120-receipt-details').replaceChildren();
  }

  function resetFormAndTarget() {
    selectedTarget = null;
    previewOp = null;
    invalidatePreview();
    if (el('r120-target-card')) {
      el('r120-target-card').replaceChildren(
        node('p', 'Введите Telegram ID или @username существующего пользователя. Новые аккаунты поиском не создаются.', 'muted'),
      );
    }
    if (el('r120-credit-panel')) el('r120-credit-panel').hidden = true;
    if (el('r120-form-target-summary')) el('r120-form-target-summary').replaceChildren();
    if (el('r120-amount')) el('r120-amount').value = '';
    if (el('r120-reason')) el('r120-reason').value = '';
    if (el('r120-mode')) el('r120-mode').value = 'live';
  }

  function clearSensitiveState(statusMessage = '', isError = false) {
    loadSeq++;
    resolveSeq++;
    auditSeq++;
    auditCursor = null;
    resetFormAndTarget();
    clearReceipt();
    if (el('r120-selector-value')) el('r120-selector-value').value = '';
    if (el('r120-audit-target-filter')) el('r120-audit-target-filter').value = '';
    if (el('r120-audit-receipt-filter')) el('r120-audit-receipt-filter').value = '';
    if (el('r120-audit-list')) el('r120-audit-list').replaceChildren();
    if (el('r120-audit-more')) el('r120-audit-more').hidden = true;
    setStatus('r120-status', statusMessage, isError);
    setStatus('r120-audit-status', '', false);
  }

  function renderSelectedTargetCard(target) {
    const card = el('r120-target-card');
    if (!card) return;
    card.replaceChildren();
    const box = node('article', undefined, 'card r114-item-card');
    box.id = 'r120-resolved-target';
    box.append(node('h3', `Найден получатель: TG ID ${target.telegram_id}`));
    box.append(node('p', `User UUID: ${target.target_user_id}`, 'muted'));
    box.append(node('p', `Username: ${target.username ? '@' + target.username : 'не задан'} · Ревизия кошелька: ${target.wallet_revision}`));
    box.append(
      node(
        'p',
        `Текущий баланс live: ${target.mode_balances.live.available} (резерв ${target.mode_balances.live.reserved}) · demo: ${target.mode_balances.demo.available} (резерв ${target.mode_balances.demo.reserved}) ${FIXED_UNIT}`,
      ),
    );
    const actions = node('div', undefined, 'actions');
    const selectBtn = node('button', 'Выбрать получателя и перейти к начислению →');
    selectBtn.id = 'r120-select-target-btn';
    selectBtn.type = 'button';
    selectBtn.onclick = () => openCreditFormForTarget();

    const clearBtn = node('button', 'Сбросить выбор', 'btn-secondary');
    clearBtn.id = 'r120-clear-target-btn';
    clearBtn.type = 'button';
    clearBtn.onclick = () => {
      resetFormAndTarget();
      setStatus('r120-status', 'Выбор получателя сброшен.');
    };
    actions.append(selectBtn, clearBtn);
    box.append(actions);
    card.append(box);
  }

  function openCreditFormForTarget() {
    if (!selectedTarget) return;
    clearReceipt();
    invalidatePreview();
    const summary = el('r120-form-target-summary');
    summary.replaceChildren(
      node('strong', `Получатель (только чтение): TG ID ${selectedTarget.telegram_id} · ${selectedTarget.username ? '@' + selectedTarget.username : 'без username'}`),
      node('p', `UUID: ${selectedTarget.target_user_id} · Ревизия: ${selectedTarget.wallet_revision} · live=${selectedTarget.mode_balances.live.available}, demo=${selectedTarget.mode_balances.demo.available} ${FIXED_UNIT}`, 'muted'),
    );
    el('r120-credit-panel').hidden = false;
    el('r120-amount')?.focus?.();
    setStatus('r120-status', `Выбран получатель ${selectedTarget.telegram_id}. Укажите режим, сумму и причину для расчёта preview.`);
  }

  async function resolveTarget() {
    if (!isAuthenticated()) {
      clearSensitiveState('Войдите заново через Telegram.', true);
      return;
    }
    const kind = el('r120-selector-kind')?.value || 'telegram_id';
    const rawVal = el('r120-selector-value')?.value.trim() ?? '';
    if (!rawVal) {
      setStatus('r120-status', 'Введите Telegram ID или @username существующего пользователя.', true);
      return;
    }
    let normalizedValue = rawVal;
    if (kind === 'telegram_id') {
      if (!/^[1-9]\d{0,18}$/.test(rawVal) || BigInt(rawVal) > MAX_TELEGRAM_ID) {
        setStatus('r120-status', 'Введите положительный числовой Telegram ID аккаунта (ID групп и отрицательные ID не допускаются).', true);
        return;
      }
    } else {
      normalizedValue = rawVal.replace(/^@+/, '').trim();
      if (!normalizedValue) {
        setStatus('r120-status', 'Введите непустой @username получателя.', true);
        return;
      }
    }

    const seq = ++resolveSeq;
    resetFormAndTarget();
    clearReceipt();
    el('r120-target-card').replaceChildren(node('p', 'Поиск существующего аккаунта…', 'muted'));
    setStatus('r120-status', 'Поиск получателя…');

    try {
      const res = await apiRequest('/api/v1/admin/manual-credit-targets/resolve', {
        method: 'POST',
        body: JSON.stringify({ kind, value: normalizedValue }),
      });
      if (seq !== resolveSeq || !isAuthenticated()) return;
      selectedTarget = normalizeTarget(res, kind, normalizedValue);
      renderSelectedTargetCard(selectedTarget);
      setStatus('r120-status', `Получатель ${selectedTarget.telegram_id} найден. Подтвердите выбор перед заполнением суммы.`);
    } catch (error) {
      if (seq !== resolveSeq) return;
      if (handleRevokeIfNeeded(error)) return;
      el('r120-target-card').replaceChildren(node('p', formatError(error), 'notice'));
      setStatus('r120-status', formatError(error), true);
    }
  }

  async function requestPreview() {
    if (!selectedTarget) {
      setStatus('r120-status', 'Сначала найдите и выберите получателя.', true);
      return;
    }
    if (!isAuthenticated()) {
      clearSensitiveState('Войдите заново через Telegram.', true);
      return;
    }
    const mode = el('r120-mode')?.value || 'live';
    if (mode !== 'live' && mode !== 'demo') {
      setStatus('r120-status', 'Допустимы только режимы live или demo.', true);
      return;
    }
    const amountRaw = el('r120-amount')?.value.trim() ?? '';
    if (!/^[1-9]\d{0,5}$/.test(amountRaw)) {
      setStatus('r120-status', `Сумма должна быть целым числом от 1 до ${MAX_MANUAL_AMOUNT}.`, true);
      return;
    }
    const amount = parseInt(amountRaw, 10);
    if (amount < 1 || amount > MAX_MANUAL_AMOUNT) {
      setStatus('r120-status', `Сумма начисления допустима только в диапазоне 1..${MAX_MANUAL_AMOUNT} ${FIXED_UNIT}.`, true);
      return;
    }
    const reason = el('r120-reason')?.value.trim() ?? '';
    if (reason.length < MIN_REASON_LEN || reason.length > MAX_REASON_LEN) {
      setStatus('r120-status', `Причина обязательна и должна содержать от ${MIN_REASON_LEN} до ${MAX_REASON_LEN} символов.`, true);
      return;
    }

    const payload = {
      target_user_id: selectedTarget.target_user_id,
      target_telegram_id: selectedTarget.telegram_id,
      selector_kind: selectedTarget.selector_kind,
      selector_value: selectedTarget.selector_value,
      mode,
      amount,
      unit: FIXED_UNIT,
      reason,
      expected_revision: selectedTarget.wallet_revision,
    };
    previewOp = opKey(previewOp, payload);
    const currentOp = previewOp;

    await runMutation(async () => {
      setStatus('r120-status', 'Расчёт серверного предпросмотра (без изменения баланса)…');
      try {
        const res = await apiRequest('/api/v1/admin/manual-credits/preview', {
          method: 'POST',
          headers: { 'Idempotency-Key': currentOp.key },
          body: JSON.stringify(payload),
        });
        if (!isAuthenticated()) return;
        previewOp = null;
        previewData = normalizePreview(res);
        confirmOp = null;
        renderPreviewBox(previewData);
        setStatus('r120-status', 'Серверный предпросмотр сформирован. Проверьте суммы и подтвердите начисление.');
      } catch (error) {
        if (handleRevokeIfNeeded(error)) return;
        invalidatePreview();
        setStatus('r120-status', formatError(error), true);
      }
    });
  }

  function renderPreviewBox(preview) {
    const details = el('r120-preview-details');
    details.replaceChildren();
    details.append(
      node('p', `Получатель: TG ID ${preview.target_telegram_id} · UUID ${preview.target_user_id}`),
      node('p', `Начисление: +${preview.amount} ${preview.unit} в режим ${preview.mode} (только зачисление, без списаний)`),
      node('p', `Баланс до: available=${preview.before.available}, reserved=${preview.before.reserved} → после (preview): available=${preview.after.available}, reserved=${preview.after.reserved}`),
      node('p', `Категория финансирования: ${preview.funding_origin} · Источник: ${preview.source_kind} · Рефералы: ${preview.referral_eligibility} (не внешняя покупка PAID)`, 'notice'),
      node('p', `Причина: ${preview.reason}`),
      node('p', `Preview ID: ${preview.preview_id} · Ревизия CAS: ${preview.expected_revision} · Истекает: ${preview.expires_at ?? 'через 5 мин'}`, 'muted'),
      node('p', `Fingerprint: ${preview.fingerprint}`, 'muted'),
    );
    el('r120-confirm-check').checked = false;
    el('r120-confirm-btn').disabled = true;
    el('r120-preview-box').hidden = false;
  }

  function renderReceipt(raw) {
    const receipt = raw?.receipt ?? raw?.data ?? raw ?? {};
    const opId = String(receipt.operation_id ?? receipt.receipt_id ?? receipt.id ?? '');
    const beforeAvail = String(receipt.before_available ?? receipt.before?.available ?? previewData?.before?.available ?? 'н/д');
    const beforeRes = String(receipt.before_reserved ?? receipt.before?.reserved ?? previewData?.before?.reserved ?? 'н/д');
    const afterAvail = String(receipt.after_available ?? receipt.after?.available ?? 'н/д');
    const afterRes = String(receipt.after_reserved ?? receipt.after?.reserved ?? 'н/д');

    const details = el('r120-receipt-details');
    details.replaceChildren();
    details.append(
      node('p', `Квитанция (operation_id): ${opId}`),
      node('p', `Получатель: TG ID ${receipt.target_telegram_id ?? selectedTarget?.telegram_id ?? 'н/д'} · UUID ${receipt.target_user_id ?? selectedTarget?.target_user_id ?? 'н/д'}`),
      node('p', `Сумма: +${receipt.amount ?? previewData?.amount ?? ''} ${receipt.unit ?? FIXED_UNIT} · Режим: ${receipt.mode ?? previewData?.mode ?? 'live'}`),
      node('p', `Фактический баланс: до (${beforeAvail}, резерв ${beforeRes}) → после (${afterAvail}, резерв ${afterRes})`),
      node('p', `Классификация: ${receipt.funding_origin ?? 'PROMOTIONAL'} / ${receipt.source_kind ?? 'MANUAL'} / рефералы: ${receipt.referral_eligibility ?? 'INELIGIBLE'}`),
      node('p', `Причина: ${receipt.reason ?? previewData?.reason ?? ''}`),
      node('p', formatNoticeStatus(receipt), 'notice'),
    );
    if (receipt.ledger_id) {
      details.append(node('p', `Ledger ID: ${receipt.ledger_id}${receipt.domain_event_id ? ' · Event ID: ' + receipt.domain_event_id : ''}`, 'muted'));
    }

    const toAuditBtn = el('r120-receipt-to-audit-btn');
    if (toAuditBtn) {
      toAuditBtn.onclick = () => {
        if (el('r120-audit-receipt-filter')) el('r120-audit-receipt-filter').value = opId;
        auditCursor = null;
        void loadAudit(false);
        el('r120-audit-section')?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
      };
    }
    el('r120-receipt-box').hidden = false;

    if (selectedTarget && /^\d+$/.test(afterAvail)) {
      const m = String(receipt.mode ?? previewData?.mode ?? 'live');
      if (selectedTarget.mode_balances[m]) {
        selectedTarget.mode_balances[m].available = afterAvail;
        if (/^\d+$/.test(afterRes)) selectedTarget.mode_balances[m].reserved = afterRes;
      }
      if (receipt.new_revision !== undefined && receipt.new_revision !== null) {
        selectedTarget.wallet_revision = String(receipt.new_revision);
      } else if (/^\d+$/.test(selectedTarget.wallet_revision)) {
        selectedTarget.wallet_revision = String(BigInt(selectedTarget.wallet_revision) + 1n);
      }
      renderSelectedTargetCard(selectedTarget);
    }
  }

  async function confirmManualCredit() {
    if (!previewData || !el('r120-confirm-check')?.checked) return;
    if (!isAuthenticated()) {
      clearSensitiveState('Войдите заново через Telegram.', true);
      return;
    }
    const payload = {
      expected_revision: previewData.expected_revision,
      preview_id: previewData.preview_id,
      fingerprint: previewData.fingerprint,
    };
    confirmOp = opKey(confirmOp, payload);
    const currentOp = confirmOp;

    await runMutation(async () => {
      setStatus('r120-status', 'Выполнение подтверждённого ручного начисления…');
      try {
        const res = await apiRequest('/api/v1/admin/manual-credits/confirm', {
          method: 'POST',
          headers: { 'Idempotency-Key': currentOp.key },
          body: JSON.stringify(payload),
        });
        if (!isAuthenticated()) return;
        confirmOp = null;
        renderReceipt(res);
        invalidatePreview();
        el('r120-amount').value = '';
        el('r120-reason').value = '';
        el('r120-credit-panel').hidden = true;
        auditCursor = null;
        await loadAudit(false);
        setStatus('r120-status', 'Ручное начисление подтверждено и зафиксировано в неизменяемом журнале.');
      } catch (error) {
        if (handleRevokeIfNeeded(error)) return;
        if (error?.status !== 503) {
          confirmOp = null;
        }
        if (error?.status === 409) {
          invalidatePreview();
        }
        setStatus('r120-status', formatError(error), true);
      }
    });
  }

  function renderAuditItem(entry) {
    const safe = redactSecrets(entry || {});
    const beforeVal = safe.before?.value ?? safe.before;
    const afterVal = safe.after?.value ?? safe.after;
    const val = safe.value ?? (afterVal && typeof afterVal === 'object' ? afterVal : safe);

    const card = node('article', undefined, 'card r114-item-card');
    const opId = val.operation_id ?? safe.receipt_id ?? safe.id ?? 'н/д';
    const ts = safe.occurred_at ?? safe.created_at ?? 'н/д';
    card.append(node('h3', `Ручное промо-начисление (PROMOTIONAL / MANUAL) · ${ts}`));
    card.append(node('p', `Квитанция: ${opId} · Target UUID: ${val.target_user_id ?? safe.target_id ?? 'н/д'}`));

    const amountStr = val.amount !== undefined && val.amount !== null ? `+${val.amount} ${val.unit ?? FIXED_UNIT}` : 'н/д';
    card.append(node('p', `Сумма: ${amountStr}${val.mode ? ' · Режим: ' + val.mode : ''} · Не является пополнением PAID / без рефералов`));

    const beforeStr = beforeVal && typeof beforeVal === 'object'
      ? `available=${beforeVal.available ?? 'н/д'}, reserved=${beforeVal.reserved ?? 'н/д'}`
      : 'н/д (legacy)';
    const afterStr = afterVal && typeof afterVal === 'object'
      ? `available=${afterVal.available ?? 'н/д'}, reserved=${afterVal.reserved ?? 'н/д'}`
      : (val.available !== undefined ? `available=${val.available}, reserved=${val.reserved ?? '0'}` : 'н/д');
    card.append(node('p', `До: ${beforeStr} → После: ${afterStr}`, 'muted'));

    if (safe.reason) card.append(node('p', `Причина: ${safe.reason}`));
    const meta = [
      safe.actor_id ? `Оператор: ${safe.actor_id}` : '',
      safe.source_namespace ? `Источник: ${safe.source_namespace}` : '',
    ].filter(Boolean);
    if (meta.length) card.append(node('p', meta.join(' · '), 'muted'));
    return card;
  }

  async function loadAudit(append = false) {
    if (!isAuthenticated()) return;
    const seq = ++auditSeq;
    setStatus('r120-audit-status', 'Загрузка истории ручных начислений…');
    try {
      const qs = new URLSearchParams({ domain: 'manual_credit', limit: '20' });
      const targetFilter = el('r120-audit-target-filter')?.value.trim() ?? '';
      const receiptFilter = el('r120-audit-receipt-filter')?.value.trim() ?? '';
      if (targetFilter) qs.set('target_id', targetFilter);
      if (receiptFilter) qs.set('receipt_id', receiptFilter);
      if (append && auditCursor) qs.set('cursor', auditCursor);

      const data = await apiRequest('/api/v1/admin/audit?' + qs);
      if (seq !== auditSeq || !isAuthenticated()) return;

      const items = data.items ?? [];
      const list = el('r120-audit-list');
      if (!append) list.replaceChildren();
      if (!append && !items.length) {
        list.append(node('p', 'Записей ручных начислений по выбранному фильтру пока нет.', 'muted'));
      } else {
        for (const item of items) list.append(renderAuditItem(item));
      }
      auditCursor = data.next_cursor ?? null;
      if (el('r120-audit-more')) el('r120-audit-more').hidden = !auditCursor;
      setStatus('r120-audit-status', `Показано записей: ${list.querySelectorAll('article').length}.`);
    } catch (error) {
      if (seq !== auditSeq) return;
      if (handleRevokeIfNeeded(error)) return;
      setStatus('r120-audit-status', formatError(error), true);
    }
  }

  function ensureShell(container) {
    const sec = container || mountContainer || el('admin-manual-credit');
    if (!sec) return null;
    if (shellBuilt && sec.querySelector('#r120-manual-credit-root')) return sec;
    shellBuilt = true;

    const root = node('div');
    root.id = 'r120-manual-credit-root';

    const h1 = node('h1', 'Ручное начисление токенов (PROMOTIONAL / MANUAL)');
    h1.tabIndex = -1;
    const lead = node('p', 'Поиск существующего аккаунта, серверный preview баланса до/после, подтверждение начисления и неизменяемый аудит', 'lead');
    const notice = node('p', 'Ручное начисление создаёт только PROMOTIONAL / MANUAL средства (без статуса оплаты PAID и без реферальных вознаграждений). Списания и массовые начисления не поддерживаются.', 'notice');
    const status = node('p', '', 'status');
    status.id = 'r120-status';

    // A69: Target resolution
    const lookupPanel = node('section', undefined, 'card');
    lookupPanel.id = 'r120-lookup-section';
    lookupPanel.append(node('h2', '1. Поиск получателя (A69)'));

    const resolveForm = node('form', undefined, 'r114-toolbar');
    resolveForm.id = 'r120-resolve-form';
    resolveForm.noValidate = true;
    const resolveGrid = node('div', undefined, 'r114-field-grid');

    const kindLabel = node('label', 'Способ поиска');
    const kindSel = document.createElement('select');
    kindSel.id = 'r120-selector-kind';
    for (const [val, lbl] of [['telegram_id', 'Числовой Telegram ID'], ['username', '@username']]) {
      const opt = document.createElement('option');
      opt.value = val;
      opt.textContent = lbl;
      kindSel.append(opt);
    }
    kindLabel.append(kindSel);

    const valLabel = node('label', 'Идентификатор получателя');
    const valInput = document.createElement('input');
    valInput.id = 'r120-selector-value';
    valInput.type = 'text';
    valInput.placeholder = 'Например: 101 или @alice';
    valLabel.append(valInput);

    resolveGrid.append(kindLabel, valLabel);
    const resolveActions = node('div', undefined, 'actions');
    const resolveBtn = node('button', 'Найти получателя');
    resolveBtn.id = 'r120-resolve-submit';
    resolveBtn.type = 'submit';
    resolveActions.append(resolveBtn);
    resolveForm.append(resolveGrid, resolveActions);

    const targetCard = node('div', undefined, 'r114-list');
    targetCard.id = 'r120-target-card';
    targetCard.append(node('p', 'Введите Telegram ID или @username существующего пользователя. Новые аккаунты поиском не создаются.', 'muted'));
    lookupPanel.append(resolveForm, targetCard);

    // A70 + A71: Form, Preview & Confirm/Receipt
    const creditPanel = node('section', undefined, 'card r114-subpanel');
    creditPanel.id = 'r120-credit-panel';
    creditPanel.hidden = true;
    creditPanel.append(node('h2', '2. Параметры и preview начисления (A70)'));

    const targetSummary = node('div', undefined, 'notice');
    targetSummary.id = 'r120-form-target-summary';

    const previewForm = node('form', undefined, 'r114-toolbar');
    previewForm.id = 'r120-preview-form';
    previewForm.noValidate = true;
    const formGrid = node('div', undefined, 'r114-field-grid');

    const modeLabel = node('label', 'Режим кошелька');
    const modeSel = document.createElement('select');
    modeSel.id = 'r120-mode';
    for (const [val, lbl] of [['live', 'live (основной)'], ['demo', 'demo (демо)']]) {
      const opt = document.createElement('option');
      opt.value = val;
      opt.textContent = lbl;
      modeSel.append(opt);
    }
    modeLabel.append(modeSel);

    const amtLabel = node('label', `Сумма (целое 1..${MAX_MANUAL_AMOUNT})`);
    const amtInput = document.createElement('input');
    amtInput.id = 'r120-amount';
    amtInput.type = 'number';
    amtInput.min = '1';
    amtInput.max = String(MAX_MANUAL_AMOUNT);
    amtInput.step = '1';
    amtInput.placeholder = '1..100000';
    amtLabel.append(amtInput);

    const unitLabel = node('label', 'Единица');
    const unitInput = document.createElement('input');
    unitInput.id = 'r120-unit';
    unitInput.type = 'text';
    unitInput.value = FIXED_UNIT;
    unitInput.readOnly = true;
    unitLabel.append(unitInput);

    formGrid.append(modeLabel, amtLabel, unitLabel);

    const reasonLabel = node('label', 'Основание / причина начисления (5..500 символов)');
    const reasonInput = document.createElement('textarea');
    reasonInput.id = 'r120-reason';
    reasonInput.rows = 3;
    reasonInput.minLength = MIN_REASON_LEN;
    reasonInput.maxLength = MAX_REASON_LEN;
    reasonInput.placeholder = 'Укажите проверяемую причину начисления';
    reasonLabel.append(reasonInput);

    const formActions = node('div', undefined, 'actions');
    const previewBtn = node('button', 'Рассчитать preview →');
    previewBtn.id = 'r120-preview-submit';
    previewBtn.type = 'submit';
    const backLookupBtn = node('button', '← Изменить получателя', 'btn-secondary');
    backLookupBtn.id = 'r120-back-to-lookup';
    backLookupBtn.type = 'button';
    formActions.append(previewBtn, backLookupBtn);
    previewForm.append(formGrid, reasonLabel, formActions);

    const previewBox = node('div', undefined, 'r114-preview-box');
    previewBox.id = 'r120-preview-box';
    previewBox.hidden = true;
    previewBox.append(node('h3', '3. Подтверждение начисления (A71)'));
    const previewDetails = node('div');
    previewDetails.id = 'r120-preview-details';

    const confirmCheckLabel = node('label');
    const confirmCheck = document.createElement('input');
    confirmCheck.id = 'r120-confirm-check';
    confirmCheck.type = 'checkbox';
    confirmCheckLabel.append(
      confirmCheck,
      document.createTextNode(' Подтверждаю разовое промо-начисление (PROMOTIONAL / MANUAL, не PAID и без рефералов)'),
    );

    const confirmActions = node('div', undefined, 'actions');
    const confirmBtn = node('button', 'Подтвердить начисление');
    confirmBtn.id = 'r120-confirm-btn';
    confirmBtn.type = 'button';
    confirmBtn.disabled = true;
    const cancelPrevBtn = node('button', 'Отменить preview', 'btn-secondary');
    cancelPrevBtn.id = 'r120-cancel-preview-btn';
    cancelPrevBtn.type = 'button';
    confirmActions.append(confirmBtn, cancelPrevBtn);
    previewBox.append(previewDetails, confirmCheckLabel, confirmActions);

    creditPanel.append(targetSummary, previewForm, previewBox);

    const receiptBox = node('section', undefined, 'card r114-preview-box');
    receiptBox.id = 'r120-receipt-box';
    receiptBox.hidden = true;
    receiptBox.append(node('h2', 'Квитанция подтверждённого начисления (A71)'));
    const receiptDetails = node('div');
    receiptDetails.id = 'r120-receipt-details';
    const receiptActions = node('div', undefined, 'actions');
    const toAuditBtn = node('button', 'Найти в истории аудита →');
    toAuditBtn.id = 'r120-receipt-to-audit-btn';
    toAuditBtn.type = 'button';
    receiptActions.append(toAuditBtn);
    receiptBox.append(receiptDetails, receiptActions);

    // A72: Audit history
    const auditPanel = node('section', undefined, 'card r114-subpanel');
    auditPanel.id = 'r120-audit-section';
    auditPanel.append(node('h2', '4. История и аудит ручных начислений (A72)'));
    const auditStatus = node('p', '', 'status');
    auditStatus.id = 'r120-audit-status';

    const auditForm = node('form', undefined, 'r114-toolbar');
    auditForm.id = 'r120-audit-filter-form';
    const auditGrid = node('div', undefined, 'r114-field-grid');

    const tFilterLabel = node('label', 'Фильтр target_id (UUID / TG ID)');
    const tFilterInput = document.createElement('input');
    tFilterInput.id = 'r120-audit-target-filter';
    tFilterInput.type = 'text';
    tFilterLabel.append(tFilterInput);

    const rFilterLabel = node('label', 'Фильтр receipt_id / operation_id (UUID)');
    const rFilterInput = document.createElement('input');
    rFilterInput.id = 'r120-audit-receipt-filter';
    rFilterInput.type = 'text';
    rFilterLabel.append(rFilterInput);

    auditGrid.append(tFilterLabel, rFilterLabel);
    const auditActions = node('div', undefined, 'actions');
    const auditReloadBtn = node('button', 'Обновить историю');
    auditReloadBtn.id = 'r120-audit-reload';
    auditReloadBtn.type = 'submit';
    const auditClearBtn = node('button', 'Сбросить фильтры', 'btn-secondary');
    auditClearBtn.id = 'r120-audit-clear';
    auditClearBtn.type = 'button';
    auditActions.append(auditReloadBtn, auditClearBtn);
    auditForm.append(auditGrid, auditActions);

    const auditList = node('div', undefined, 'r114-list');
    auditList.id = 'r120-audit-list';
    const auditMoreBtn = node('button', 'Показать ещё', 'btn-secondary');
    auditMoreBtn.id = 'r120-audit-more';
    auditMoreBtn.type = 'button';
    auditMoreBtn.hidden = true;

    auditPanel.append(auditStatus, auditForm, auditList, auditMoreBtn);
    root.append(h1, lead, notice, status, lookupPanel, creditPanel, receiptBox, auditPanel);
    sec.replaceChildren(root);

    // Wire events
    resolveForm.onsubmit = event => {
      event.preventDefault();
      void resolveTarget();
    };
    previewForm.onsubmit = event => {
      event.preventDefault();
      void requestPreview();
    };
    modeSel.onchange = () => invalidatePreview();
    amtInput.oninput = () => invalidatePreview();
    reasonInput.oninput = () => invalidatePreview();
    backLookupBtn.onclick = () => {
      el('r120-credit-panel').hidden = true;
      invalidatePreview();
      el('r120-selector-value')?.focus?.();
    };
    confirmCheck.onchange = () => {
      confirmBtn.disabled = !confirmCheck.checked || !previewData;
    };
    confirmBtn.onclick = () => void confirmManualCredit();
    cancelPrevBtn.onclick = () => {
      invalidatePreview();
      setStatus('r120-status', 'Предпросмотр отменён. Средства не начислялись.');
    };
    auditForm.onsubmit = event => {
      event.preventDefault();
      auditCursor = null;
      void loadAudit(false);
    };
    auditClearBtn.onclick = () => {
      tFilterInput.value = '';
      rFilterInput.value = '';
      auditCursor = null;
      void loadAudit(false);
    };
    auditMoreBtn.onclick = () => void loadAudit(true);

    return sec;
  }

  async function openManualCredit(container) {
    const root = ensureShell(container);
    if (!root) return;
    if (!isAuthenticated()) {
      clearSensitiveState('Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++loadSeq;
    auditCursor = null;
    await loadAudit(false);
    if (seq === loadSeq && isAuthenticated()) {
      setStatus('r120-status', selectedTarget ? `Готово для TG ID ${selectedTarget.telegram_id}.` : 'Готово. Найдите получателя по Telegram ID или @username.');
    }
  }

  async function openAudit(container) {
    const root = ensureShell(container);
    if (!root) return;
    if (!isAuthenticated()) {
      clearSensitiveState('Войдите заново через Telegram.', true);
      return;
    }
    auditCursor = null;
    await loadAudit(false);
    el('r120-audit-section')?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
  }

  function init(opts = {}) {
    if (opts && Object.keys(opts).length) customHost = opts;
    if (opts?.mountNode) mountContainer = opts.mountNode;
    ensureShell(mountContainer);
  }

  function mount(container) {
    mountContainer = container;
    ensureShell(container);
  }

  function reset() {
    clearSensitiveState('', false);
  }

  window.R120ManualCredit = {
    init,
    mount,
    openManualCredit,
    openAudit,
    load: openManualCredit,
    reset,
  };
})();
