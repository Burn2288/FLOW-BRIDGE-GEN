/* R1-18: Admin Referral Policy (A60), Synthetic Preview & Cutover Gate / Prospective Rollback (A61), Referral Audit History (A62). */
'use strict';
(() => {
  const SECRET_KEY_RE = /^(secret|secret_value|api_key|access_token|refresh_token|token|password|_private|authorization|credentials|raw_sql)$/i;

  const TRIGGER_LABELS = {
    CAPTURE_V1: 'CAPTURE_V1 — начисление при подтверждённом списании за генерацию',
    TOPUP_V2: 'TOPUP_V2 — начисление при подтверждённом реальном пополнении',
  };

  let customHost = null;
  let mountContainer = null;
  let shellBuilt = false;
  let loadSeq = 0;
  let auditSeq = 0;

  let currentPolicy = null;
  let previewData = null;
  let previewDraft = null;
  let previewOp = null;
  let publishOp = null;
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

  function formatBpsPercent(bps) {
    const raw = String(bps ?? '').trim();
    if (!/^\d+$/.test(raw)) return 'н/д';
    const padded = raw.padStart(3, '0');
    const whole = padded.slice(0, -2);
    const frac = padded.slice(-2);
    return `${raw} bps (${whole}.${frac}%)`;
  }

  function setStatus(message, isError = false) {
    const target = el('r118-admin-status');
    if (!target) return;
    target.textContent = message;
    target.dataset.error = isError ? 'true' : 'false';
  }

  function formatError(error) {
    const code = error?.code ? ` · ${error.code}` : '';
    const detail = error?.message && error.message !== 'Операция не подтверждена сервером.' ? ` ${error.message}` : '';
    if (error?.code === 'REFERRAL_POLICY_UNAPPROVED') {
      return `Требуется подтверждение первичного включения TOPUP_V2 (409${code}).${detail}`;
    }
    if (error?.code === 'PREVIEW_STALE') {
      return `Предпросмотр устарел (409${code}). Запросите новый синтетический предпросмотр.`;
    }
    if (error?.status === 409) {
      return `Конфликт ревизий или ключа (409${code}).${detail || ' Обновите политику и повторите предпросмотр.'}`;
    }
    if (error?.status === 422) {
      return `Ошибка проверки данных (422${code}).${detail || ' Проверьте параметры политики.'}`;
    }
    if (error?.status === 503) {
      return `Сервис временно недоступен (503${code}). Данные формы сохранены.`;
    }
    return `${error?.message || 'Операция не выполнена.'}${code}`;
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

  function normalizePolicy(raw) {
    const data = raw?.data ?? raw ?? {};
    const version = data.version ?? data.active_version ?? data;
    const payload = data.payload ?? data.policy ?? data;
    const trigger_mode = payload.trigger_mode ?? version.trigger_mode ?? 'CAPTURE_V1';
    const rate_bps = payload.rate_bps ?? version.rate_bps ?? 0;
    const revision = String(version.revision ?? payload.revision ?? data.revision ?? '0');
    const cutoff_activated_at = payload.cutoff_activated_at ?? version.cutoff_activated_at ?? data.cutoff_activated_at ?? null;
    const min_eligible_units = payload.min_eligible_units ?? version.min_eligible_units ?? 1;
    const active_version_id = version.id ?? data.active_version_id ?? null;
    const is_rollback = Boolean(version.is_rollback ?? payload.is_rollback);
    const v2_cutover_done = Boolean(cutoff_activated_at || trigger_mode === 'TOPUP_V2' || data.v2_cutover_done);
    return {
      trigger_mode,
      rate_bps,
      revision,
      cutoff_activated_at,
      min_eligible_units,
      active_version_id,
      is_rollback,
      v2_cutover_done,
      raw: data,
    };
  }

  function getRoot() {
    return mountContainer || el('admin-referrals');
  }

  function invalidatePreview() {
    previewData = null;
    previewDraft = null;
    if (el('r118-preview-box')) el('r118-preview-box').hidden = true;
    if (el('r118-preview-details')) el('r118-preview-details').replaceChildren();
    if (el('r118-confirm-check')) el('r118-confirm-check').checked = false;
    if (el('r118-v2-approval-check')) el('r118-v2-approval-check').checked = false;
    if (el('r118-approval-ref')) el('r118-approval-ref').value = '';
    if (el('r118-publish-btn')) el('r118-publish-btn').disabled = true;
  }

  function needsInitialV2Gate(draftMode) {
    if (!currentPolicy) return false;
    if (previewData?.requires_initial_v2_approval === true) return true;
    return currentPolicy.trigger_mode === 'CAPTURE_V1' && !currentPolicy.v2_cutover_done && draftMode === 'TOPUP_V2';
  }

  function syncPublishDisabled() {
    const btn = el('r118-publish-btn');
    const confirmCheck = el('r118-confirm-check');
    if (!btn || !confirmCheck) return;
    if (!previewData || !previewDraft || !confirmCheck.checked) {
      btn.disabled = true;
      return;
    }
    if (needsInitialV2Gate(previewDraft.trigger_mode)) {
      const v2Check = el('r118-v2-approval-check');
      const refInp = el('r118-approval-ref');
      btn.disabled = !(v2Check?.checked && refInp?.value.trim());
      return;
    }
    btn.disabled = false;
  }

  function ensureShell(container) {
    const root = container || getRoot();
    if (!root) return null;
    if (shellBuilt && el('r118-policy-current')) return root;
    shellBuilt = true;
    mountContainer = root;

    const h1 = node('h1', 'Реферальная политика');
    h1.tabIndex = -1;
    const lead = node('p', 'Переход CAPTURE_V1 ↔ TOPUP_V2, ставка в bps, синтетический предпросмотр и журнал изменений', 'lead');
    const notice = node(
      'p',
      'Рекомендованные 5% (500 bps) и TOPUP_V2 не применяются автоматически без явной публикации. Откат действует только на будущие события и не превращает V2-начисления в V1.',
      'notice',
    );

    const actions = node('div', undefined, 'actions');
    const reloadBtn = node('button', 'Обновить политику');
    reloadBtn.id = 'r118-reload-btn';
    reloadBtn.type = 'button';
    reloadBtn.onclick = () => void openReferrals();
    const rollbackBtn = node('button', 'Подготовить откат к CAPTURE_V1 (новая ревизия)');
    rollbackBtn.id = 'r118-rollback-v1-btn';
    rollbackBtn.type = 'button';
    rollbackBtn.hidden = true;
    rollbackBtn.onclick = () => prepareProspectiveRollback();
    actions.append(reloadBtn, rollbackBtn);

    const status = node('p', '', 'notice');
    status.id = 'r118-admin-status';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');

    const currentCard = node('section', undefined, 'card');
    currentCard.id = 'r118-policy-current';

    const form = node('form', undefined, 'card');
    form.id = 'r118-policy-form';
    form.append(node('h2', 'Черновик изменения политики'));

    const modeField = node('div', undefined, 'form-field');
    const modeLabel = node('label', 'Режим триггера (trigger_mode)');
    modeLabel.htmlFor = 'r118-trigger-mode';
    const modeSel = node('select');
    modeSel.id = 'r118-trigger-mode';
    modeSel.append(
      new Option('CAPTURE_V1 — с подтверждённых списаний генераций', 'CAPTURE_V1'),
      new Option('TOPUP_V2 — с подтверждённых реальных пополнений', 'TOPUP_V2'),
    );
    modeField.append(modeLabel, modeSel);

    const rateField = node('div', undefined, 'form-field');
    const rateLabel = node('label', 'Ставка, bps (0..10000; 0 — отключить новые начисления)');
    rateLabel.htmlFor = 'r118-rate-bps';
    const rateInput = node('input');
    rateInput.id = 'r118-rate-bps';
    rateInput.type = 'text';
    rateInput.inputMode = 'numeric';
    rateInput.required = true;
    const rateHint = node('small', '500 bps = 5.00%', 'muted');
    rateHint.id = 'r118-rate-hint';
    rateField.append(rateLabel, rateInput, rateHint);

    const minField = node('div', undefined, 'form-field');
    const minLabel = node('label', 'Минимальная база начисления (min_eligible_units >= 1)');
    minLabel.htmlFor = 'r118-min-units';
    const minInput = node('input');
    minInput.id = 'r118-min-units';
    minInput.type = 'text';
    minInput.inputMode = 'numeric';
    minInput.value = '1';
    minInput.required = true;
    minField.append(minLabel, minInput);

    const reasonField = node('div', undefined, 'form-field');
    const reasonLabel = node('label', 'Причина изменения (обязательно)');
    reasonLabel.htmlFor = 'r118-reason';
    const reasonInput = node('input');
    reasonInput.id = 'r118-reason';
    reasonInput.maxLength = 200;
    reasonInput.required = true;
    reasonField.append(reasonLabel, reasonInput);

    const updateRateHint = () => {
      rateHint.textContent = `Эквивалент: ${formatBpsPercent(rateInput.value)}`;
      invalidatePreview();
    };
    modeSel.onchange = invalidatePreview;
    rateInput.oninput = updateRateHint;
    minInput.oninput = invalidatePreview;
    reasonInput.oninput = invalidatePreview;

    const formActions = node('div', undefined, 'actions');
    const previewBtn = node('button', 'Предпросмотр (синтетический)', 'primary');
    previewBtn.id = 'r118-preview-btn';
    previewBtn.type = 'button';
    previewBtn.onclick = () => void runPreview();
    formActions.append(previewBtn);

    const previewBox = node('div', undefined, 'r114-preview-box');
    previewBox.id = 'r118-preview-box';
    previewBox.hidden = true;
    const previewTitle = node('h3', 'Синтетический предпросмотр политики');
    const previewBadge = node('p', 'Маркировка: СИНТЕТИЧЕСКИЙ ПРЕДПРОСМОТР (is_synthetic) — реальный баланс и прошлые события не изменяются.', 'notice');
    previewBadge.id = 'r118-synthetic-badge';
    const previewDetails = node('div');
    previewDetails.id = 'r118-preview-details';

    const confirmLabel = node('label');
    const confirmCheck = node('input');
    confirmCheck.type = 'checkbox';
    confirmCheck.id = 'r118-confirm-check';
    confirmCheck.onchange = syncPublishDisabled;
    confirmLabel.append(confirmCheck, document.createTextNode(' Подтверждаю публикацию показанной реферальной политики'));

    const v2Gate = node('div', undefined, 'r114-field-row');
    v2Gate.id = 'r118-v2-cutover-gate';
    v2Gate.hidden = true;
    v2Gate.append(node('p', 'Первичный переход CAPTURE_V1 → TOPUP_V2 требует явного подтверждения cutover (D05).', 'notice'));
    const v2Label = node('label');
    const v2Check = node('input');
    v2Check.type = 'checkbox';
    v2Check.id = 'r118-v2-approval-check';
    v2Check.onchange = syncPublishDisabled;
    v2Label.append(v2Check, document.createTextNode(' Подтверждаю утверждённый первичный cutover TOPUP_V2'));
    const refField = node('div', undefined, 'form-field');
    const refLabel = node('label', 'Код / ссылка утверждения cutover (approval_reference)');
    refLabel.htmlFor = 'r118-approval-ref';
    const refInput = node('input');
    refInput.id = 'r118-approval-ref';
    refInput.maxLength = 120;
    refInput.oninput = syncPublishDisabled;
    refField.append(refLabel, refInput);
    v2Gate.append(v2Label, refField);

    const publishActions = node('div', undefined, 'actions');
    const publishBtn = node('button', 'Опубликовать политику', 'primary');
    publishBtn.id = 'r118-publish-btn';
    publishBtn.type = 'submit';
    publishBtn.disabled = true;
    publishActions.append(publishBtn);

    previewBox.append(previewTitle, previewBadge, previewDetails, confirmLabel, v2Gate, publishActions);

    form.onsubmit = event => {
      event.preventDefault();
      void publishPolicy();
    };
    form.append(modeField, rateField, minField, reasonField, formActions, previewBox);

    const auditCard = node('section', undefined, 'card');
    auditCard.id = 'r118-audit-section';
    const auditActions = node('div', undefined, 'actions');
    const auditReload = node('button', 'Обновить журнал аудита');
    auditReload.id = 'r118-audit-reload';
    auditReload.type = 'button';
    auditReload.onclick = () => {
      auditCursor = null;
      void loadAudit(false);
    };
    auditActions.append(auditReload);
    const auditList = node('div', undefined, 'r114-list');
    auditList.id = 'r118-audit-list';
    const auditMore = node('button', 'Ещё записи аудита');
    auditMore.id = 'r118-audit-more';
    auditMore.type = 'button';
    auditMore.hidden = true;
    auditMore.onclick = () => void loadAudit(true);
    auditCard.append(node('h2', 'История реферальной политики и аудит (API129 domain=referral)'), auditActions, auditList, auditMore);

    root.replaceChildren(h1, lead, notice, actions, status, currentCard, form, auditCard);
    return root;
  }

  function renderCurrentPolicy(policy) {
    currentPolicy = policy;
    const box = el('r118-policy-current');
    if (!box) return;
    box.replaceChildren(node('h2', 'Текущая опубликованная политика'));
    box.append(
      node('p', `Триггер: ${TRIGGER_LABELS[policy.trigger_mode] ?? policy.trigger_mode}`),
      node('p', `Ставка: ${formatBpsPercent(policy.rate_bps)} · Мин. база: ${policy.min_eligible_units} · Ревизия: ${policy.revision}`),
    );
    if (policy.cutoff_activated_at) {
      box.append(node('p', `Cutoff V2 активирован: ${policy.cutoff_activated_at}`, 'notice'));
    } else {
      const badge = node('p', 'Отложено: V2 не активирован (действует CAPTURE_V1)', 'notice');
      badge.id = 'r118-v2-deferred-badge';
      box.append(badge);
    }
    if (policy.active_version_id) {
      box.append(node('p', `Версия: ${policy.active_version_id}`, 'muted'));
    }
    box.append(node('p', 'Исключения: test, demo, manual, promo, self-referral и недоказанные legacy-фонды не получают вознаграждение.', 'muted'));

    if (el('r118-trigger-mode')) el('r118-trigger-mode').value = policy.trigger_mode;
    if (el('r118-rate-bps')) el('r118-rate-bps').value = String(policy.rate_bps);
    if (el('r118-rate-hint')) el('r118-rate-hint').textContent = `Эквивалент: ${formatBpsPercent(policy.rate_bps)}`;
    if (el('r118-min-units')) el('r118-min-units').value = String(policy.min_eligible_units);
    if (el('r118-rollback-v1-btn')) el('r118-rollback-v1-btn').hidden = policy.trigger_mode !== 'TOPUP_V2';
  }

  function prepareProspectiveRollback() {
    if (!currentPolicy) return;
    el('r118-trigger-mode').value = 'CAPTURE_V1';
    el('r118-rate-bps').value = String(currentPolicy.rate_bps);
    el('r118-rate-hint').textContent = `Эквивалент: ${formatBpsPercent(currentPolicy.rate_bps)}`;
    el('r118-reason').value = 'Перспективный откат на CAPTURE_V1';
    invalidatePreview();
    el('r118-reason').focus();
    setStatus('Подготовлен откат к CAPTURE_V1 новой ревизией. Выполните синтетический предпросмотр и подтверждение.');
  }

  function readDraft() {
    const trigger_mode = el('r118-trigger-mode').value;
    const rateRaw = el('r118-rate-bps').value.trim();
    const minRaw = el('r118-min-units').value.trim();
    const reason = el('r118-reason').value.trim();
    if (!['CAPTURE_V1', 'TOPUP_V2'].includes(trigger_mode)) {
      return { error: 'Выберите допустимый режим триггера.' };
    }
    if (!/^\d+$/.test(rateRaw)) {
      return { error: 'Ставка (rate_bps) должна быть целым числом от 0 до 10000.' };
    }
    const rate_bps = parseInt(rateRaw, 10);
    if (rate_bps < 0 || rate_bps > 10000) {
      return { error: 'Ставка (rate_bps) должна быть в диапазоне 0..10000.' };
    }
    if (!/^[1-9]\d*$/.test(minRaw)) {
      return { error: 'Минимальная база начисления должна быть положительным целым числом.' };
    }
    const min_eligible_units = parseInt(minRaw, 10);
    if (!reason) {
      return { error: 'Укажите причину изменения политики.' };
    }
    return {
      draft: {
        expected_revision: String(currentPolicy?.revision ?? '0'),
        trigger_mode,
        rate_bps,
        min_eligible_units,
        reason,
      },
    };
  }

  async function runPreview() {
    if (!currentPolicy) return;
    const parsed = readDraft();
    if (parsed.error) {
      setStatus(parsed.error, true);
      return;
    }
    previewOp = opKey(previewOp, parsed.draft);
    const currentOp = previewOp;
    await runMutation(async () => {
      setStatus('Расчёт синтетического предпросмотра…');
      try {
        const res = await apiRequest('/api/v1/admin/referral-policy/preview', {
          method: 'POST',
          headers: { 'Idempotency-Key': currentOp.key },
          body: JSON.stringify(parsed.draft),
        });
        if (!isAuthenticated()) return;
        previewOp = null;
        previewData = res?.preview ? { ...res.preview, ...res } : res;
        previewDraft = parsed.draft;

        const details = el('r118-preview-details');
        details.replaceChildren();
        details.append(
          node('p', `Новый режим: ${parsed.draft.trigger_mode} · Новая ставка: ${formatBpsPercent(parsed.draft.rate_bps)} · Ревизия CAS: ${parsed.draft.expected_revision}`),
          node('p', previewData?.cutoff_note || 'Cutoff: изменение распространяется только на будущие подтверждённые события; ранее созданные V1 и V2 фонды не переписываются.'),
          node('p', 'Исключения: test, demo, manual, promo, self_referral, unknown_legacy.', 'muted'),
        );
        if (previewData?.example || previewData?.synthetic_example) {
          const ex = redactSecrets(previewData.example ?? previewData.synthetic_example);
          details.append(node('pre', JSON.stringify(ex, null, 2)));
        } else if (previewData?.diff) {
          details.append(node('pre', JSON.stringify(redactSecrets(previewData.diff), null, 2)));
        }

        const requireV2 = needsInitialV2Gate(parsed.draft.trigger_mode);
        el('r118-v2-cutover-gate').hidden = !requireV2;
        el('r118-confirm-check').checked = false;
        el('r118-v2-approval-check').checked = false;
        el('r118-approval-ref').value = '';
        el('r118-preview-box').hidden = false;
        syncPublishDisabled();
        setStatus('Синтетический предпросмотр сформирован. Подтвердите публикацию.');
      } catch (error) {
        if (isAuthenticated()) setStatus(formatError(error), true);
      }
    });
  }

  async function publishPolicy() {
    if (!previewData || !previewDraft || !el('r118-confirm-check').checked) return;
    const requireV2 = needsInitialV2Gate(previewDraft.trigger_mode);
    const approvalRef = el('r118-approval-ref')?.value.trim() || '';
    if (requireV2 && (!el('r118-v2-approval-check').checked || !approvalRef)) {
      setStatus('Для первичного перехода CAPTURE_V1 → TOPUP_V2 требуется подтверждение cutover и approval_reference.', true);
      return;
    }
    const payload = {
      expected_revision: String(previewData.revision ?? previewDraft.expected_revision),
      preview_id: previewData.preview_id ?? previewData.id ?? undefined,
      fingerprint: previewData.fingerprint ?? undefined,
      trigger_mode: previewDraft.trigger_mode,
      rate_bps: previewDraft.rate_bps,
      min_eligible_units: previewDraft.min_eligible_units,
      reason: previewDraft.reason,
      is_rollback: currentPolicy?.trigger_mode === 'TOPUP_V2' && previewDraft.trigger_mode === 'CAPTURE_V1',
      ...(requireV2 ? { initial_v2_cutover_approved: true, approval_reference: approvalRef } : {}),
    };
    publishOp = opKey(publishOp, payload);
    const currentOp = publishOp;
    await runMutation(async () => {
      setStatus('Публикация реферальной политики…');
      try {
        await apiRequest('/api/v1/admin/referral-policy/publish', {
          method: 'POST',
          headers: { 'Idempotency-Key': currentOp.key },
          body: JSON.stringify(payload),
        });
        if (!isAuthenticated()) return;
        publishOp = null;
        invalidatePreview();
        el('r118-reason').value = '';
        auditCursor = null;
        await openReferrals();
        setStatus('Реферальная политика опубликована новой версией.');
      } catch (error) {
        if (isAuthenticated()) setStatus(formatError(error), true);
      }
    });
  }

  function renderAuditItem(entry) {
    const card = node('article', undefined, 'card r114-item-card');
    const op = entry.operation ?? entry.action ?? 'referral.event';
    card.append(node('h3', `${op} · ${entry.occurred_at ?? entry.created_at ?? 'н/д'}`));
    if (entry.reason) card.append(node('p', `Причина: ${entry.reason}`));
    const metaParts = [
      entry.actor_id ? `actor: ${entry.actor_id}` : '',
      entry.source_namespace ? `источник: ${entry.source_namespace}` : '',
      entry.receipt_id ? `receipt: ${entry.receipt_id}` : '',
    ].filter(Boolean);
    if (metaParts.length) card.append(node('p', metaParts.join(' · '), 'muted'));

    const formatSide = side => {
      if (side === null || side === undefined) return 'н/д (legacy)';
      const val = side.value ?? side;
      return JSON.stringify(redactSecrets(val));
    };
    card.append(node('p', `До: ${formatSide(entry.before)} → После: ${formatSide(entry.after)}`, 'muted'));
    return card;
  }

  async function loadAudit(append = false) {
    if (!isAuthenticated()) return;
    const seq = ++auditSeq;
    try {
      const qs = new URLSearchParams({ domain: 'referral', limit: '20' });
      if (append && auditCursor) qs.set('cursor', auditCursor);
      const data = await apiRequest('/api/v1/admin/audit?' + qs);
      if (seq !== auditSeq || !isAuthenticated()) return;
      const items = data.items ?? [];
      const list = el('r118-audit-list');
      if (!append) list.replaceChildren();
      if (!append && !items.length) {
        list.append(node('p', 'Записей аудита по реферальной политике пока нет.', 'muted'));
      } else {
        for (const item of items) list.append(renderAuditItem(item));
      }
      auditCursor = data.next_cursor ?? null;
      if (el('r118-audit-more')) el('r118-audit-more').hidden = !auditCursor;
    } catch (error) {
      if (seq === auditSeq && isAuthenticated()) {
        setStatus(formatError(error), true);
      }
    }
  }

  async function openReferrals(container) {
    const root = ensureShell(container);
    if (!root) return;
    if (!isAuthenticated()) {
      setStatus('Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++loadSeq;
    setStatus('Загрузка реферальной политики…');
    invalidatePreview();
    try {
      const data = await apiRequest('/api/v1/admin/referral-policy');
      if (seq !== loadSeq || !isAuthenticated()) return;
      renderCurrentPolicy(normalizePolicy(data));
      auditCursor = null;
      await loadAudit(false);
      if (seq === loadSeq && isAuthenticated()) {
        setStatus('Реферальная политика загружена.');
      }
    } catch (error) {
      if (seq === loadSeq && isAuthenticated()) {
        setStatus(formatError(error), true);
      }
    }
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
    loadSeq++;
    auditSeq++;
    currentPolicy = null;
    auditCursor = null;
    previewOp = null;
    publishOp = null;
    invalidatePreview();
    if (el('r118-policy-current')) el('r118-policy-current').replaceChildren();
    if (el('r118-audit-list')) el('r118-audit-list').replaceChildren();
    if (el('r118-admin-status')) el('r118-admin-status').textContent = '';
    if (el('r118-reason')) el('r118-reason').value = '';
  }

  window.R118ReferralsAdmin = {
    init,
    mount,
    openReferrals,
    load: openReferrals,
    reset,
  };
})();
