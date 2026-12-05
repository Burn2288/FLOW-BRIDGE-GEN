/* R1-15: ADMIN Tariffs UI (A57-A59).
 * Zero client-side floating-point money calculation; retail values come exclusively from the server.
 */
'use strict';
(() => {
  const UNKNOWN_PRICE_TEXT = 'Цена недоступна. Запуск закрыт.';
  const SECRET_KEY_RE = /^(secret_value|api_key|access_token|refresh_token|token|password|_private|authorization|credentials)$/i;

  let tariffsSeq = 0;
  let tariffsCursor = null;
  let currentTariff = null;
  let currentBindingId = null;
  let currentRevision = '0';
  let currentDraftVersion = null;
  let currentPreview = null;
  let saveOp = null;
  let publishOp = null;
  let rollbackTarget = null;
  let rollbackOp = null;
  let versionsCursor = null;
  let initialized = false;

  const host = () => window.__r114AdminHost;
  const el = id => document.getElementById(id);

  function node(tag, text, className) {
    const n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (className) n.className = className;
    return n;
  }

  function fieldBlock(labelText, inputEl, hintText) {
    const wrap = node('div', undefined, 'form-field');
    const label = node('label', labelText);
    if (inputEl.id) label.htmlFor = inputEl.id;
    wrap.append(label, inputEl);
    if (hintText) wrap.append(node('small', hintText, 'muted'));
    return wrap;
  }

  function redactSecrets(value, parentKey = '') {
    if (value === null || value === undefined || typeof value !== 'object') return value;
    if (Array.isArray(value)) return value.map(item => redactSecrets(item, parentKey));
    const out = {};
    for (const [k, v] of Object.entries(value)) {
      if (SECRET_KEY_RE.test(k) || (parentKey === 'secret' && k === 'value')) continue;
      out[k] = redactSecrets(v, k);
    }
    return out;
  }

  function setStatus(message, isError = false) {
    const target = el('tariffs-status');
    if (!target) return;
    target.textContent = message;
    target.dataset.error = isError ? 'true' : 'false';
  }

  function formatError(error) {
    const code = error?.code ? ` · ${error.code}` : '';
    if (error?.status === 409) {
      return `Конфликт ревизий или данных (409${code}). Обновите тарифы и проверьте изменение заново.`;
    }
    if (error?.status === 422) {
      return `Ошибка проверки данных тарифа (422${code}). Проверьте заполненные поля.`;
    }
    if (error?.status === 503) {
      return `Сервис временно недоступен (503${code}). Текущие поля формы сохранены.`;
    }
    return `${error?.message || 'Операция не выполнена.'}${code}`;
  }

  function opKey(slot, payload) {
    const serialized = JSON.stringify(payload);
    if (slot && slot.payload === serialized) return slot;
    return { payload: serialized, key: crypto.randomUUID() };
  }

  async function runMutation(fn) {
    const h = host();
    if (!h?.isAuthenticated() || h.isMutationPending()) return;
    h.setMutationPending(true);
    try {
      await fn();
    } finally {
      h.setMutationPending(false);
    }
  }

  function formatRetail(item) {
    const policy = item?.published ?? item?.current ?? item;
    const available = item?.price_available;
    const units = item?.retail_units ?? policy?.retail_units;
    if (available === false || units === null || units === undefined || units === '') {
      return UNKNOWN_PRICE_TEXT;
    }
    const unitName = item?.retail_unit ?? policy?.retail_unit ?? 'darkflow_token';
    return `${String(units)} ${unitName}`;
  }

  function formatMarkup(policy) {
    if (!policy) return 'не задана';
    if (policy.markup_kind === 'percent') {
      return `процентная: ${policy.markup_bps ?? '0'} bps`;
    }
    if (policy.markup_kind === 'fixed') {
      return `фиксированная: ${policy.markup_fixed ?? '0'} darkflow_token`;
    }
    return String(policy.markup_kind ?? 'не задана');
  }

  function formatBaseCost(policy) {
    if (!policy || policy.source_cost === null || policy.source_cost === undefined || policy.source_cost === '') {
      return 'н/д';
    }
    const parts = [String(policy.source_cost), policy.source_currency || '', policy.source_unit || ''].filter(Boolean);
    const basis = policy.basis ? ` / ${policy.basis}` : '';
    return parts.join(' ') + basis;
  }

  function formatFx(policy) {
    if (!policy) return 'FX: н/д';
    const src = policy.fx_source ? policy.fx_source : 'источник не указан';
    const exp = policy.fx_expires_at ? `до ${policy.fx_expires_at}` : 'срок не задан';
    const obs = policy.cost_observed_at ? `наблюдение ${policy.cost_observed_at}` : '';
    return [src, exp, obs].filter(Boolean).join(' · ');
  }

  function buildShell() {
    const root = el('admin-tariffs');
    if (!root || (initialized && el('tariffs-list'))) return;
    initialized = true;
    root.replaceChildren();

    const h1 = node('h1', 'Тарифы и наценки');
    h1.tabIndex = -1;
    const lead = node('p', 'Версионированные тарифы моделей, provenance FX и розничная цена в darkflow_token', 'lead');
    const notice = node(
      'p',
      'Розничная цена рассчитывается только сервером с округлением вверх (CEILING). Опубликованная версия не пересчитывает ранее оформленные неистёкшие котировки.',
      'notice',
    );

    const topActions = node('div', undefined, 'actions');
    const reloadBtn = node('button', 'Обновить тарифы');
    reloadBtn.id = 'tariffs-reload';
    reloadBtn.type = 'button';
    reloadBtn.onclick = () => void load(false);
    topActions.append(reloadBtn);

    const status = node('p', '', 'notice');
    status.id = 'tariffs-status';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');

    const list = node('div', undefined, 'r114-list');
    list.id = 'tariffs-list';

    const moreBtn = node('button', 'Ещё тарифы');
    moreBtn.id = 'tariffs-more';
    moreBtn.type = 'button';
    moreBtn.hidden = true;
    moreBtn.onclick = () => void load(true);

    // Editor section (A58)
    const editor = node('section', undefined, 'card');
    editor.id = 'tariff-editor';
    editor.hidden = true;
    const editorTitle = node('h2', 'Редактор тарифа');
    editorTitle.id = 'tariff-editor-title';
    const metaBox = node('div');
    metaBox.id = 'tariff-meta';

    const form = node('form');
    form.id = 'tariff-form';

    const markupKind = document.createElement('select');
    markupKind.id = 'tariff-markup-kind';
    const optPct = node('option', 'Процентная наценка (bps)');
    optPct.value = 'percent';
    const optFix = node('option', 'Фиксированная наценка (darkflow_token)');
    optFix.value = 'fixed';
    markupKind.append(optPct, optFix);

    const markupBps = document.createElement('input');
    markupBps.id = 'tariff-markup-bps';
    markupBps.type = 'text';
    markupBps.inputMode = 'numeric';
    markupBps.pattern = '[0-9]{1,6}';

    const markupFixed = document.createElement('input');
    markupFixed.id = 'tariff-markup-fixed';
    markupFixed.type = 'text';
    markupFixed.inputMode = 'numeric';
    markupFixed.pattern = '[0-9]{1,7}';

    const sourceCost = document.createElement('input');
    sourceCost.id = 'tariff-source-cost';
    sourceCost.type = 'text';
    sourceCost.placeholder = 'Напр. 0.125 (пусто — цена недоступна)';

    const sourceCurrency = document.createElement('input');
    sourceCurrency.id = 'tariff-source-currency';
    sourceCurrency.type = 'text';
    sourceCurrency.maxLength = 32;

    const sourceUnit = document.createElement('input');
    sourceUnit.id = 'tariff-source-unit';
    sourceUnit.type = 'text';
    sourceUnit.maxLength = 64;

    const basis = document.createElement('select');
    basis.id = 'tariff-basis';
    for (const b of ['request', 'utf16', 'image', 'second', 'started_minute', 'token']) {
      const o = node('option', b);
      o.value = b;
      basis.append(o);
    }

    const convNum = document.createElement('input');
    convNum.id = 'tariff-conversion-num';
    convNum.type = 'text';
    convNum.inputMode = 'numeric';

    const convDen = document.createElement('input');
    convDen.id = 'tariff-conversion-den';
    convDen.type = 'text';
    convDen.inputMode = 'numeric';

    const convRev = document.createElement('input');
    convRev.id = 'tariff-conversion-revision';
    convRev.type = 'text';
    convRev.maxLength = 64;

    const fxSource = document.createElement('input');
    fxSource.id = 'tariff-fx-source';
    fxSource.type = 'text';
    fxSource.maxLength = 120;

    const fxExpires = document.createElement('input');
    fxExpires.id = 'tariff-fx-expires';
    fxExpires.type = 'text';
    fxExpires.placeholder = 'ISO-8601 UTC';

    const costObserved = document.createElement('input');
    costObserved.id = 'tariff-cost-observed';
    costObserved.type = 'text';
    costObserved.placeholder = 'ISO-8601 UTC';

    const costValidUntil = document.createElement('input');
    costValidUntil.id = 'tariff-cost-valid-until';
    costValidUntil.type = 'text';
    costValidUntil.placeholder = 'ISO-8601 UTC';

    const freeApproved = document.createElement('input');
    freeApproved.id = 'tariff-free-approved';
    freeApproved.type = 'checkbox';
    const freeLabel = node('label');
    freeLabel.append(freeApproved, document.createTextNode(' Разрешён бесплатный маршрут (free_route_approved, только явно)'));

    const reason = document.createElement('input');
    reason.id = 'tariff-reason';
    reason.type = 'text';
    reason.maxLength = 200;

    const formActions = node('div', undefined, 'actions');
    const saveDraftBtn = node('button', 'Сохранить черновик тарифа', 'primary');
    saveDraftBtn.id = 'tariff-save-draft';
    saveDraftBtn.type = 'button';
    const previewBtn = node('button', 'Предпросмотр и расчёт');
    previewBtn.id = 'tariff-preview-btn';
    previewBtn.type = 'button';
    previewBtn.disabled = true;
    const cancelBtn = node('button', 'Назад / отмена');
    cancelBtn.id = 'tariff-cancel-btn';
    cancelBtn.type = 'button';
    formActions.append(saveDraftBtn, previewBtn, cancelBtn);

    const bpsField = fieldBlock('Наценка, bps (0–100000)', markupBps);
    bpsField.id = 'tariff-bps-field';
    const fixedField = fieldBlock('Фиксированная наценка, darkflow_token (0–1000000)', markupFixed);
    fixedField.id = 'tariff-fixed-field';

    form.append(
      fieldBlock('Тип наценки', markupKind),
      bpsField,
      fixedField,
      fieldBlock('Базовая стоимость провайдера (точная строка)', sourceCost),
      fieldBlock('Валюта источника', sourceCurrency),
      fieldBlock('Единица источника', sourceUnit),
      fieldBlock('База расчёта (basis)', basis),
      fieldBlock('Числитель конверсии (conversion_num)', convNum),
      fieldBlock('Знаменатель конверсии (conversion_den)', convDen),
      fieldBlock('Ревизия курса (conversion_revision)', convRev),
      fieldBlock('Источник курса (fx_source)', fxSource),
      fieldBlock('Срок действия FX (fx_expires_at)', fxExpires),
      fieldBlock('Время наблюдения стоимости (cost_observed_at)', costObserved),
      fieldBlock('Действительно до (cost_valid_until)', costValidUntil),
      freeLabel,
      fieldBlock('Причина изменения', reason),
      formActions,
    );

    // Preview box
    const previewBox = node('div', undefined, 'r114-preview-box');
    previewBox.id = 'tariff-preview-box';
    previewBox.hidden = true;
    const previewTitle = node('h3', 'Предпросмотр публикации тарифа');
    const previewDetails = node('div');
    previewDetails.id = 'tariff-preview-details';
    const publishConfirmLabel = node('label');
    const publishConfirm = document.createElement('input');
    publishConfirm.id = 'tariff-publish-confirm';
    publishConfirm.type = 'checkbox';
    publishConfirmLabel.append(
      publishConfirm,
      document.createTextNode(' Подтверждаю публикацию показанного тарифа (прежние неистёкшие котировки не меняются)'),
    );
    const previewActions = node('div', undefined, 'actions');
    const publishBtn = node('button', 'Опубликовать тариф', 'primary');
    publishBtn.id = 'tariff-publish-btn';
    publishBtn.type = 'button';
    publishBtn.disabled = true;
    previewActions.append(publishBtn);
    previewBox.append(previewTitle, previewDetails, publishConfirmLabel, previewActions);

    // History & rollback panel (A59)
    const historyPanel = node('div', undefined, 'r114-subpanel');
    historyPanel.id = 'tariff-history-panel';
    const historyTitle = node('h3', 'История версий тарифа');
    const rollbackPanel = node('div', undefined, 'r114-preview-box');
    rollbackPanel.id = 'tariff-rollback-panel';
    rollbackPanel.hidden = true;
    const rollbackSummary = node('p');
    rollbackSummary.id = 'tariff-rollback-summary';
    const rollbackReason = document.createElement('input');
    rollbackReason.id = 'tariff-rollback-reason';
    rollbackReason.type = 'text';
    rollbackReason.maxLength = 200;
    const rollbackCheckLabel = node('label');
    const rollbackCheck = document.createElement('input');
    rollbackCheck.id = 'tariff-rollback-confirm';
    rollbackCheck.type = 'checkbox';
    rollbackCheckLabel.append(rollbackCheck, document.createTextNode(' Подтверждаю откат тарифа новой версией'));
    const rollbackActions = node('div', undefined, 'actions');
    const rollbackSubmit = node('button', 'Подтвердить откат', 'primary');
    rollbackSubmit.id = 'tariff-rollback-submit';
    rollbackSubmit.type = 'button';
    rollbackSubmit.disabled = true;
    const rollbackCancel = node('button', 'Отмена');
    rollbackCancel.id = 'tariff-rollback-cancel';
    rollbackCancel.type = 'button';
    rollbackActions.append(rollbackSubmit, rollbackCancel);
    rollbackPanel.append(
      rollbackSummary,
      fieldBlock('Причина отката', rollbackReason),
      rollbackCheckLabel,
      rollbackActions,
    );
    const historyList = node('div');
    historyList.id = 'tariff-history';
    const historyMore = node('button', 'Ещё версии');
    historyMore.id = 'tariff-history-more';
    historyMore.type = 'button';
    historyMore.hidden = true;
    historyMore.onclick = () => void loadVersions(true);
    historyPanel.append(historyTitle, rollbackPanel, historyList, historyMore);

    editor.append(editorTitle, metaBox, form, previewBox, historyPanel);
    root.append(h1, lead, notice, topActions, status, list, moreBtn, editor);

    // Wire events
    markupKind.onchange = () => {
      syncMarkupVisibility();
      invalidatePreview();
    };
    form.addEventListener('input', event => {
      if (event.target.id === 'tariff-reason') return;
      invalidatePreview();
    });
    publishConfirm.onchange = () => {
      publishBtn.disabled = !publishConfirm.checked || !currentPreview;
    };
    cancelBtn.onclick = () => {
      closeEditor();
      setStatus('Редактирование отменено. Список тарифов актуален.');
    };
    saveDraftBtn.onclick = () => void saveDraft();
    previewBtn.onclick = () => void previewDraft();
    publishBtn.onclick = () => void publishTariff();
    rollbackCheck.onchange = () => {
      rollbackSubmit.disabled = !rollbackCheck.checked || !rollbackTarget;
    };
    rollbackCancel.onclick = () => resetRollback();
    rollbackSubmit.onclick = () => void submitRollback();
  }

  function syncMarkupVisibility() {
    const kind = el('tariff-markup-kind')?.value ?? 'percent';
    const bpsField = el('tariff-bps-field');
    const fixedField = el('tariff-fixed-field');
    if (bpsField) bpsField.hidden = kind !== 'percent';
    if (fixedField) fixedField.hidden = kind !== 'fixed';
  }

  function invalidatePreview() {
    currentPreview = null;
    if (el('tariff-preview-box')) el('tariff-preview-box').hidden = true;
    if (el('tariff-preview-details')) el('tariff-preview-details').replaceChildren();
    if (el('tariff-publish-confirm')) el('tariff-publish-confirm').checked = false;
    if (el('tariff-publish-btn')) el('tariff-publish-btn').disabled = true;
  }

  function resetRollback() {
    rollbackTarget = null;
    rollbackOp = null;
    if (el('tariff-rollback-panel')) el('tariff-rollback-panel').hidden = true;
    if (el('tariff-rollback-summary')) el('tariff-rollback-summary').textContent = '';
    if (el('tariff-rollback-reason')) el('tariff-rollback-reason').value = '';
    if (el('tariff-rollback-confirm')) el('tariff-rollback-confirm').checked = false;
    if (el('tariff-rollback-submit')) el('tariff-rollback-submit').disabled = true;
  }

  function closeEditor() {
    currentTariff = null;
    currentBindingId = null;
    currentDraftVersion = null;
    saveOp = null;
    publishOp = null;
    versionsCursor = null;
    invalidatePreview();
    resetRollback();
    if (el('tariff-editor')) el('tariff-editor').hidden = true;
    if (el('tariff-history')) el('tariff-history').replaceChildren();
    if (el('tariff-history-more')) el('tariff-history-more').hidden = true;
  }

  function reset() {
    tariffsSeq++;
    tariffsCursor = null;
    closeEditor();
    if (el('tariffs-list')) el('tariffs-list').replaceChildren();
    if (el('tariffs-more')) el('tariffs-more').hidden = true;
    setStatus('');
  }

  function populateEditor(detail) {
    const binding = detail?.binding ?? detail;
    const draft = detail?.draft ?? null;
    const published = detail?.published ?? detail?.current ?? null;
    const active = draft ?? published ?? detail;

    currentTariff = detail;
    currentBindingId = binding?.binding_id ?? detail?.binding_id;
    currentRevision = String(detail?.revision ?? detail?.head?.revision ?? active?.revision ?? '0');
    currentDraftVersion = draft?.id ?? detail?.draft_version ?? detail?.head?.draft_id ?? null;

    const title = binding?.display_name ?? binding?.title ?? binding?.model_id ?? currentBindingId;
    el('tariff-editor-title').textContent = `Тариф: ${title}`;

    const meta = el('tariff-meta');
    meta.replaceChildren(
      node('p', `Провайдер: ${binding?.provider ?? 'н/д'} · binding_id: ${currentBindingId} · ревизия: ${currentRevision}`),
      node('p', `Текущая розничная цена: ${formatRetail(detail)}`),
      node('p', `Текущий FX: ${formatFx(published ?? active)}`, 'muted'),
    );
    if (draft) {
      meta.append(node('p', `Есть сохранённый черновик (ID: ${draft.id ?? currentDraftVersion}).`, 'notice'));
    }

    el('tariff-markup-kind').value = active?.markup_kind === 'fixed' ? 'fixed' : 'percent';
    el('tariff-markup-bps').value = active?.markup_bps !== null && active?.markup_bps !== undefined ? String(active.markup_bps) : '0';
    el('tariff-markup-fixed').value = active?.markup_fixed !== null && active?.markup_fixed !== undefined ? String(active.markup_fixed) : '0';
    el('tariff-source-cost').value = active?.source_cost !== null && active?.source_cost !== undefined ? String(active.source_cost) : '';
    el('tariff-source-currency').value = active?.source_currency ?? 'USD';
    el('tariff-source-unit').value = active?.source_unit ?? 'request';
    el('tariff-basis').value = active?.basis ?? 'request';
    el('tariff-conversion-num').value = active?.conversion_num !== undefined && active?.conversion_num !== null ? String(active.conversion_num) : '1';
    el('tariff-conversion-den').value = active?.conversion_den !== undefined && active?.conversion_den !== null ? String(active.conversion_den) : '1';
    el('tariff-conversion-revision').value = active?.conversion_revision ?? 'manual-v1';
    el('tariff-fx-source').value = active?.fx_source ?? '';
    el('tariff-fx-expires').value = active?.fx_expires_at ?? '';
    el('tariff-cost-observed').value = active?.cost_observed_at ?? '';
    el('tariff-cost-valid-until').value = active?.cost_valid_until ?? '';
    el('tariff-free-approved').checked = Boolean(active?.free_route_approved);
    el('tariff-reason').value = '';

    syncMarkupVisibility();
    invalidatePreview();
    resetRollback();
    el('tariff-preview-btn').disabled = !currentDraftVersion;
    el('tariff-editor').hidden = false;
  }

  function collectDraftBody(reason) {
    const markupKind = el('tariff-markup-kind').value;
    const rawBps = el('tariff-markup-bps').value.trim();
    const rawFixed = el('tariff-markup-fixed').value.trim();
    if (markupKind === 'percent') {
      if (!/^\d+$/.test(rawBps) || BigInt(rawBps) > 100000n) {
        throw Object.assign(Error('Укажите целое значение bps от 0 до 100000.'), { status: 422 });
      }
    }
    if (markupKind === 'fixed') {
      if (!/^\d+$/.test(rawFixed) || BigInt(rawFixed) > 1000000n) {
        throw Object.assign(Error('Укажите целое значение фиксированной наценки от 0 до 1000000.'), { status: 422 });
      }
    }
    const rawCost = el('tariff-source-cost').value.trim();
    const num = el('tariff-conversion-num').value.trim();
    const den = el('tariff-conversion-den').value.trim();
    if (!/^[1-9]\d*$/.test(num) || !/^[1-9]\d*$/.test(den)) {
      throw Object.assign(Error('Числитель и знаменатель конверсии должны быть положительными целыми числами.'), { status: 422 });
    }
    return {
      markup_kind: markupKind,
      markup_bps: markupKind === 'percent' ? parseInt(rawBps, 10) : null,
      markup_fixed: markupKind === 'fixed' ? parseInt(rawFixed, 10) : null,
      source_cost: rawCost === '' ? null : rawCost,
      source_currency: el('tariff-source-currency').value.trim(),
      source_unit: el('tariff-source-unit').value.trim(),
      basis: el('tariff-basis').value,
      conversion_num: num,
      conversion_den: den,
      conversion_revision: el('tariff-conversion-revision').value.trim(),
      fx_source: el('tariff-fx-source').value.trim(),
      fx_expires_at: el('tariff-fx-expires').value.trim() || null,
      cost_observed_at: el('tariff-cost-observed').value.trim() || null,
      cost_valid_until: el('tariff-cost-valid-until').value.trim() || null,
      free_route_approved: el('tariff-free-approved').checked,
      expected_revision: currentRevision,
      reason,
    };
  }

  async function load(append = false) {
    buildShell();
    const h = host();
    if (!h?.isAuthenticated()) {
      setStatus('Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++tariffsSeq;
    setStatus('Загрузка тарифов…');
    try {
      const qs = new URLSearchParams({ limit: '20' });
      if (append && tariffsCursor) qs.set('cursor', tariffsCursor);
      const res = await h.adminRequest('/api/v1/admin/tariffs?' + qs);
      if (seq !== tariffsSeq || !h.isAuthenticated()) return;
      const items = Array.isArray(res) ? res : (res?.items ?? []);
      const list = el('tariffs-list');
      if (!append) list.replaceChildren();
      if (!append && !items.length) {
        list.append(node('p', 'Тарифов моделей пока нет.', 'muted'));
      }
      for (const item of items) {
        const policy = item.published ?? item.current ?? item;
        const bindingId = item.binding_id ?? item.id;
        const title = item.display_name ?? item.title ?? item.model_id ?? bindingId;
        const card = node('article', undefined, 'card r114-item-card');
        card.dataset.bindingId = bindingId;
        card.append(node('h2', title));
        card.append(node('p', `Провайдер: ${item.provider ?? 'н/д'} · binding_id: ${bindingId} · категория: ${item.category ?? 'н/д'}`));
        card.append(node('p', `Базовая стоимость: ${formatBaseCost(policy)} · ${formatFx(policy)}`));
        card.append(node('p', `Наценка: ${formatMarkup(policy)} · Розничная цена: ${formatRetail(item)}`));
        card.append(node('p', `Статус: ${item.state ?? policy?.state ?? 'н/д'} · ревизия: ${item.revision ?? '0'}`));
        const actions = node('div', undefined, 'actions');
        const openBtn = node('button', 'Настроить тариф');
        openBtn.type = 'button';
        openBtn.onclick = () => void openTariff(bindingId);
        actions.append(openBtn);
        card.append(actions);
        list.append(card);
      }
      tariffsCursor = res?.next_cursor ?? null;
      el('tariffs-more').hidden = !tariffsCursor;
      setStatus('Тарифы загружены. Округление розничной цены: вверх (CEILING).');
    } catch (error) {
      if (seq === tariffsSeq && h.isAuthenticated()) setStatus(formatError(error), true);
    }
  }

  async function openTariff(bindingId) {
    const h = host();
    if (!h?.isAuthenticated()) return;
    const seq = ++tariffsSeq;
    setStatus(`Загрузка тарифа ${bindingId}…`);
    try {
      const detail = await h.adminRequest('/api/v1/admin/tariffs/' + encodeURIComponent(bindingId));
      if (seq !== tariffsSeq || !h.isAuthenticated()) return;
      populateEditor(detail);
      versionsCursor = null;
      await loadVersions(false);
      if (seq === tariffsSeq && h.isAuthenticated()) {
        setStatus('Тариф загружен. Для изменения сохраните черновик и проверьте расчёт.');
      }
    } catch (error) {
      if (seq === tariffsSeq && h.isAuthenticated()) setStatus(formatError(error), true);
    }
  }

  async function loadVersions(append = false) {
    const h = host();
    if (!h?.isAuthenticated() || !currentBindingId) return;
    const seq = tariffsSeq;
    const qs = new URLSearchParams({ limit: '20' });
    if (append && versionsCursor) qs.set('cursor', versionsCursor);
    const data = await h.adminRequest('/api/v1/admin/tariffs/' + encodeURIComponent(currentBindingId) + '/versions?' + qs);
    if (seq !== tariffsSeq || !h.isAuthenticated()) return;
    const box = el('tariff-history');
    if (!append) box.replaceChildren();
    const items = data?.items ?? [];
    if (!append && !items.length) {
      box.append(node('p', 'Сохранённых версий пока нет.', 'muted'));
    }
    for (const v of items) {
      const row = node('article', undefined, 'r114-history-item');
      const retail = v.retail_units !== null && v.retail_units !== undefined
        ? `${v.retail_units} ${v.retail_unit ?? 'darkflow_token'}`
        : UNKNOWN_PRICE_TEXT;
      row.append(node('p', `Версия ${v.revision} · ${v.state} · ${formatMarkup(v)} · ${retail}`));
      row.append(node('p', `${v.created_at ?? ''} · ${v.reason ?? ''}`, 'muted'));
      if (v.rollback_of) row.append(node('p', `Откат от версии: ${v.rollback_of}`, 'muted'));
      const rbBtn = node('button', `Подготовить откат к версии ${v.revision}`);
      rbBtn.type = 'button';
      rbBtn.onclick = () => openRollback(v);
      row.append(rbBtn);
      box.append(row);
    }
    if (!append && (data?.audit ?? []).length) {
      const auditDetails = document.createElement('details');
      auditDetails.append(node('summary', 'Журнал изменений тарифа'));
      for (const ev of data.audit) {
        auditDetails.append(node('p', `${ev.action} · ${ev.created_at ?? ''} · ${ev.reason ?? ''}`));
      }
      box.append(auditDetails);
    }
    versionsCursor = data?.next_cursor ?? null;
    el('tariff-history-more').hidden = !versionsCursor;
  }

  async function saveDraft() {
    await runMutation(async () => {
      if (!currentBindingId) return;
      const h = host();
      const reason = el('tariff-reason').value.trim();
      if (!reason) {
        setStatus('Укажите причину изменения тарифа.', true);
        el('tariff-reason').focus();
        return;
      }
      const seq = tariffsSeq;
      let body;
      try {
        body = collectDraftBody(reason);
      } catch (err) {
        setStatus(formatError(err), true);
        return;
      }
      setStatus('Сохранение черновика тарифа…');
      try {
        saveOp = opKey(saveOp, body);
        const res = await h.adminRequest('/api/v1/admin/tariffs/' + encodeURIComponent(currentBindingId) + '/draft', {
          method: 'POST',
          headers: { 'Idempotency-Key': saveOp.key },
          body: saveOp.payload,
        });
        if (seq !== tariffsSeq || !h.isAuthenticated()) return;
        currentRevision = String(res?.revision ?? currentRevision);
        currentDraftVersion = res?.draft_version ?? res?.draft?.id ?? res?.id ?? currentDraftVersion;
        el('tariff-preview-btn').disabled = !currentDraftVersion;
        invalidatePreview();
        setStatus(`Черновик сохранён (ревизия ${currentRevision}). Выполните предпросмотр расчёта.`);
      } catch (error) {
        if (seq === tariffsSeq && h.isAuthenticated()) setStatus(formatError(error), true);
      }
    });
  }

  async function previewDraft() {
    await runMutation(async () => {
      if (!currentBindingId || !currentDraftVersion) return;
      const h = host();
      const seq = tariffsSeq;
      setStatus('Серверный предпросмотр расчёта тарифа…');
      try {
        const res = await h.adminRequest('/api/v1/admin/tariffs/' + encodeURIComponent(currentBindingId) + '/preview', {
          method: 'POST',
          body: JSON.stringify({ draft_version: currentDraftVersion, expected_revision: currentRevision }),
        });
        if (seq !== tariffsSeq || !h.isAuthenticated()) return;
        currentPreview = res;
        const details = el('tariff-preview-details');
        details.replaceChildren();
        const retailDisplay = formatRetail(res);
        details.append(node('p', `Итоговая розничная цена (сервер): ${retailDisplay}`));
        details.append(node('p', `Preview ID: ${res?.preview_id ?? res?.id ?? 'н/д'} · ревизия ${res?.revision ?? currentRevision}`));
        if (res?.diff !== undefined) {
          const safeDiff = redactSecrets(res.diff);
          if (safeDiff && typeof safeDiff === 'object' && !Array.isArray(safeDiff)) {
            for (const [k, v] of Object.entries(safeDiff)) {
              details.append(node('p', `${k}: ${typeof v === 'object' ? JSON.stringify(v) : String(v)}`, 'muted'));
            }
          } else {
            details.append(node('p', JSON.stringify(safeDiff), 'muted'));
          }
        }
        el('tariff-publish-confirm').checked = false;
        el('tariff-publish-btn').disabled = true;
        el('tariff-preview-box').hidden = false;
        setStatus('Предпросмотр готов. Подтвердите публикацию тарифа.');
      } catch (error) {
        if (seq === tariffsSeq && h.isAuthenticated()) setStatus(formatError(error), true);
      }
    });
  }

  async function publishTariff() {
    await runMutation(async () => {
      if (!currentBindingId || !currentPreview || !el('tariff-publish-confirm').checked) return;
      const h = host();
      const reason = el('tariff-reason').value.trim();
      if (!reason) {
        setStatus('Укажите причину публикации тарифа.', true);
        el('tariff-reason').focus();
        return;
      }
      const seq = tariffsSeq;
      const body = {
        preview_id: currentPreview.preview_id ?? currentPreview.id,
        fingerprint: currentPreview.fingerprint,
        expected_revision: String(currentPreview.revision ?? currentRevision),
        reason,
      };
      setStatus('Публикация новой версии тарифа…');
      try {
        publishOp = opKey(publishOp, body);
        await h.adminRequest('/api/v1/admin/tariffs/' + encodeURIComponent(currentBindingId) + '/publish', {
          method: 'POST',
          headers: { 'Idempotency-Key': publishOp.key },
          body: publishOp.payload,
        });
        if (seq !== tariffsSeq || !h.isAuthenticated()) return;
        await openTariff(currentBindingId);
        await load(false);
        if (h.isAuthenticated()) setStatus('Тариф опубликован новой версией. Активные котировки не пересчитаны.');
      } catch (error) {
        if (seq === tariffsSeq && h.isAuthenticated()) setStatus(formatError(error), true);
      }
    });
  }

  function openRollback(version) {
    rollbackTarget = version;
    rollbackOp = null;
    el('tariff-rollback-summary').textContent = `Откат к версии ${version.revision} (${formatMarkup(version)}) новой версией тарифа`;
    el('tariff-rollback-reason').value = '';
    el('tariff-rollback-confirm').checked = false;
    el('tariff-rollback-submit').disabled = true;
    el('tariff-rollback-panel').hidden = false;
    el('tariff-rollback-reason').focus();
  }

  async function submitRollback() {
    await runMutation(async () => {
      if (!currentBindingId || !rollbackTarget || !el('tariff-rollback-confirm').checked) return;
      const h = host();
      const reason = el('tariff-rollback-reason').value.trim();
      if (!reason) {
        setStatus('Укажите причину отката тарифа.', true);
        el('tariff-rollback-reason').focus();
        return;
      }
      const seq = tariffsSeq;
      const body = {
        source_version: rollbackTarget.id,
        expected_revision: currentRevision,
        reason,
      };
      setStatus('Выполнение отката тарифа новой версией…');
      try {
        rollbackOp = opKey(rollbackOp, body);
        await h.adminRequest('/api/v1/admin/tariffs/' + encodeURIComponent(currentBindingId) + '/rollback', {
          method: 'POST',
          headers: { 'Idempotency-Key': rollbackOp.key },
          body: rollbackOp.payload,
        });
        if (seq !== tariffsSeq || !h.isAuthenticated()) return;
        resetRollback();
        await openTariff(currentBindingId);
        await load(false);
        if (h.isAuthenticated()) setStatus('Откат тарифа опубликован новой версией.');
      } catch (error) {
        if (seq === tariffsSeq && h.isAuthenticated()) setStatus(formatError(error), true);
      }
    });
  }

  window.R115Tariffs = { load, reset };
})();
