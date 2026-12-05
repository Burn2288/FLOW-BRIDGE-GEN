/* R1-14: Studios (A48), Models & Capabilities (A49-A52), Category Routes (A53-A55), Version History & Rollback (A56). */
'use strict';
(() => {
  const host = window.__r114AdminHost;
  if (!host) return;
  const el = id => host.element(id);

  const CATEGORY_LABELS = {
    image: 'Изображения',
    video: 'Видео',
    audio: 'Аудио',
    music: 'Музыка',
    voice: 'Голос',
    speech: 'Речь',
  };
  const POLICY_LABELS = {
    deterministic_priority: 'Детерминированный приоритет',
    explicit_user_choice: 'Явный выбор пользователя',
  };
  const SECRET_KEY_RE = /^(secret_value|api_key|access_token|refresh_token|token|password|_private|authorization|credentials)$/i;

  let studiosSeq = 0;
  let studiosCursor = null;
  let studioTarget = null;
  let studioPreview = null;
  let studioOp = null;

  let modelsSeq = 0;
  let modelsCursor = null;
  let modelCurrent = null;
  let visPreview = null;
  let capState = null;
  let capPreview = null;
  let capOp = null;
  let capHistoryCursor = null;
  let capRollbackTarget = null;
  let capRollbackOp = null;

  let routesSeq = 0;
  let routesCursor = null;
  let routeCurrent = null;
  let routePreview = null;
  let routeOp = null;
  let routeHistoryCursor = null;
  let routeRollbackTarget = null;
  let routeRollbackOp = null;

  function node(tag, text, className) {
    const n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (className) n.className = className;
    return n;
  }

  function categoryLabel(cat) {
    const key = String(cat ?? '');
    return CATEGORY_LABELS[key] ? `${CATEGORY_LABELS[key]} (${key})` : key || 'Без категории';
  }

  function policyLabel(policy) {
    const key = String(policy ?? 'deterministic_priority');
    return POLICY_LABELS[key] ? `${POLICY_LABELS[key]} (${key})` : key;
  }

  function visLabel(visibility) {
    const norm = String(visibility ?? '').toLowerCase();
    if (norm === 'visible' || visibility === true) return 'Видима';
    if (norm === 'hidden' || visibility === false) return 'Скрыта';
    return String(visibility ?? 'н/д');
  }

  function isVisibleState(model) {
    const norm = String(model?.visibility ?? '').toLowerCase();
    return norm === 'visible' || model?.visibility === true || model?.visible === true;
  }

  function deepClone(value) {
    return value === undefined ? undefined : JSON.parse(JSON.stringify(value));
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
    if (error?.status === 409) {
      return `Конфликт ревизий или данных (409${code}). Обновите данные и проверьте изменение заново.`;
    }
    if (error?.status === 422) {
      return `Ошибка проверки данных (422${code}). Проверьте корректность заполненных полей.`;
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

  function getDraftVersionId(res) {
    return res?.draft_version ?? res?.draft?.id ?? res?.draft_id ?? res?.id ?? null;
  }

  function getPreviewId(res) {
    return res?.preview_id ?? res?.preview?.preview_id ?? res?.preview?.id ?? res?.id ?? null;
  }

  function getPreviewFingerprint(res) {
    return res?.fingerprint ?? res?.preview?.fingerprint ?? null;
  }

  function getPreviewRevision(res, fallback) {
    const rev = res?.revision ?? res?.preview?.revision ?? fallback;
    return rev !== undefined && rev !== null ? String(rev) : '0';
  }

  function buildOrderedBindings(detail) {
    const payload = detail?.draft?.payload ?? detail?.draft ?? detail?.payload ?? {};
    const baseBindings = detail?.payload?.bindings ?? [];
    const draftBindings = payload?.bindings ?? baseBindings;
    const byId = new Map();
    for (const b of [...baseBindings, ...draftBindings]) {
      if (b?.binding_id && !byId.has(b.binding_id)) byId.set(b.binding_id, deepClone(b));
    }
    const ids = Array.isArray(payload?.ordered_binding_ids)
      ? payload.ordered_binding_ids
      : draftBindings.map(b => b.binding_id).filter(Boolean);
    const ordered = [];
    const seen = new Set();
    for (const id of ids) {
      const found = byId.get(id);
      if (found) {
        ordered.push(found);
        seen.add(id);
      } else if (id) {
        ordered.push({ binding_id: id, provider: 'н/д', model_id: id, display_name: id, enabled: true, compatible: true });
        seen.add(id);
      }
    }
    for (const b of byId.values()) {
      if (!seen.has(b.binding_id)) ordered.push(b);
    }
    return ordered;
  }

  /* ==================== A48: STUDIO SWITCHES ==================== */

  function resetStudioTogglePanel() {
    studioTarget = null;
    studioPreview = null;
    studioOp = null;
    if (el('studio-toggle-panel')) el('studio-toggle-panel').hidden = true;
    if (el('studio-preview-box')) el('studio-preview-box').hidden = true;
    if (el('studio-preview-details')) el('studio-preview-details').replaceChildren();
    if (el('studio-toggle-summary')) el('studio-toggle-summary').textContent = '';
    if (el('studio-toggle-reason')) el('studio-toggle-reason').value = '';
    if (el('studio-confirm-check')) el('studio-confirm-check').checked = false;
    if (el('studio-confirm-publish')) el('studio-confirm-publish').disabled = true;
    if (el('studio-discard-btn')) el('studio-discard-btn').hidden = true;
  }

  async function loadStudios(append = false) {
    if (!host.isAuthenticated()) {
      setStatus('studios-status', 'Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++studiosSeq;
    setStatus('studios-status', 'Загрузка переключателей студий…');
    try {
      const qs = new URLSearchParams({ limit: '20' });
      if (append && studiosCursor) qs.set('cursor', studiosCursor);
      const data = await host.adminRequest('/api/v1/admin/routes?' + qs);
      if (seq !== studiosSeq || !host.isAuthenticated() || host.getRoute() !== 'studios') return;
      const list = el('studios-list');
      if (!append) list.replaceChildren();
      const items = data.items ?? [];
      if (!append && !items.length) {
        list.append(node('p', 'Категорий студий пока нет.', 'muted'));
      }
      for (const item of items) {
        const card = node('article', undefined, 'card r114-item-card');
        card.dataset.studioCategory = item.category;
        card.append(node('h2', categoryLabel(item.category)));
        const enabled = Boolean(item.enabled);
        card.append(node(
          'p',
          `Студия: ${enabled ? 'Включена' : 'Отключена'} · политика: ${policyLabel(item.selection_policy)} · ревизия: ${item.revision ?? '0'} · привязок: ${(item.bindings ?? []).length}`,
        ));
        if (item.draft_id || item.draft) {
          card.append(node('p', 'Есть неопубликованный черновик изменений.', 'notice'));
        }
        const actions = node('div', undefined, 'actions');
        const toggleBtn = node('button', enabled ? 'Отключить студию' : 'Включить студию');
        toggleBtn.type = 'button';
        toggleBtn.onclick = () => void openStudioToggle(item.category);
        const routeBtn = node('button', 'Настроить маршрут →');
        routeBtn.type = 'button';
        routeBtn.onclick = () => {
          host.navigateAdmin('routes');
          void openRoute(item.category);
        };
        actions.append(toggleBtn, routeBtn);
        card.append(actions);
        list.append(card);
      }
      studiosCursor = data.next_cursor ?? null;
      el('studios-more').hidden = !studiosCursor;
      setStatus('studios-status', 'Переключатели студий загружены. Изменение требует черновика, предпросмотра и подтверждения.');
    } catch (error) {
      if (seq === studiosSeq && host.isAuthenticated()) setStatus('studios-status', formatError(error), true);
    }
  }

  async function openStudioToggle(category) {
    if (!host.isAuthenticated()) return;
    const seq = ++studiosSeq;
    setStatus('studios-status', `Загрузка маршрута категории ${category}…`);
    try {
      const detail = await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(category));
      if (seq !== studiosSeq || !host.isAuthenticated()) return;
      const currentEnabled = Boolean(detail.studio_enabled ?? detail.payload?.enabled ?? detail.version?.enabled);
      const desiredEnabled = !currentEnabled;
      const rev = String(detail.revision ?? detail.version?.revision ?? '0');
      const orderedIds = buildOrderedBindings(detail).map(b => b.binding_id);
      const selectionPolicy = detail.draft?.selection_policy ?? detail.payload?.selection_policy ?? detail.version?.selection_policy ?? 'deterministic_priority';
      studioTarget = {
        category,
        detail,
        currentEnabled,
        desiredEnabled,
        revision: rev,
        selectionPolicy,
        orderedIds,
        draftVersion: detail.draft?.id ?? detail.draft_id ?? null,
      };
      studioPreview = null;
      studioOp = null;
      el('studio-toggle-title').textContent = `Переключение студии: ${categoryLabel(category)}`;
      el('studio-toggle-summary').textContent =
        `Сейчас: ${currentEnabled ? 'Включена' : 'Отключена'} → После публикации: ${desiredEnabled ? 'Включена' : 'Отключена'} · ревизия ${rev}`;
      el('studio-toggle-reason').value = '';
      el('studio-preview-box').hidden = true;
      el('studio-preview-details').replaceChildren();
      el('studio-confirm-check').checked = false;
      el('studio-confirm-publish').disabled = true;
      el('studio-discard-btn').hidden = !(detail.draft || detail.draft_id);
      el('studio-toggle-panel').hidden = false;
      el('studio-toggle-reason').focus();
      setStatus('studios-status', 'Укажите причину и выполните предпросмотр перед публикацией.');
    } catch (error) {
      if (seq === studiosSeq && host.isAuthenticated()) setStatus('studios-status', formatError(error), true);
    }
  }

  el('studios-reload').onclick = () => void loadStudios();
  el('studios-more').onclick = () => void loadStudios(true);
  el('studios-open-routes').onclick = () => host.navigateAdmin('routes');
  el('studio-cancel-btn').onclick = () => {
    resetStudioTogglePanel();
    setStatus('studios-status', 'Переключение отменено.');
  };
  el('studio-confirm-check').onchange = () => {
    el('studio-confirm-publish').disabled = !el('studio-confirm-check').checked || !studioPreview;
  };
  el('studio-toggle-reason').oninput = () => {
    studioPreview = null;
    el('studio-preview-box').hidden = true;
    el('studio-confirm-check').checked = false;
    el('studio-confirm-publish').disabled = true;
  };

  el('studio-preview-btn').onclick = () => void runMutation(async () => {
    if (!studioTarget) return;
    const reason = el('studio-toggle-reason').value.trim();
    if (!reason) {
      setStatus('studios-status', 'Укажите причину изменения состояния студии.', true);
      el('studio-toggle-reason').focus();
      return;
    }
    const seq = studiosSeq;
    const cat = studioTarget.category;
    setStatus('studios-status', 'Сохранение черновика и подготовка предпросмотра…');
    try {
      const draftBody = {
        enabled: studioTarget.desiredEnabled,
        selection_policy: studioTarget.selectionPolicy,
        ordered_binding_ids: studioTarget.orderedIds,
        expected_revision: studioTarget.revision,
        reason,
      };
      studioOp = opKey(studioOp, draftBody);
      const draftRes = await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(cat) + '/draft', {
        method: 'PUT',
        headers: { 'Idempotency-Key': studioOp.key },
        body: studioOp.payload,
      });
      if (seq !== studiosSeq || !host.isAuthenticated()) return;
      const draftRev = String(draftRes.revision ?? studioTarget.revision);
      const draftVersion = getDraftVersionId(draftRes) ?? studioTarget.draftVersion ?? 'draft';
      studioTarget.revision = draftRev;
      studioTarget.draftVersion = draftVersion;
      el('studio-discard-btn').hidden = false;

      const prevRes = await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(cat) + '/preview', {
        method: 'POST',
        body: JSON.stringify({ draft_version: draftVersion, expected_revision: draftRev }),
      });
      if (seq !== studiosSeq || !host.isAuthenticated()) return;
      studioPreview = prevRes;
      const box = el('studio-preview-details');
      box.replaceChildren();
      if (prevRes.form_notice) box.append(node('p', prevRes.form_notice, 'notice'));
      box.append(node('p', `Preview ID: ${getPreviewId(prevRes) ?? 'н/д'} · ревизия ${getPreviewRevision(prevRes, draftRev)}`));
      if (prevRes.affected !== undefined) box.append(node('p', 'Затронуто: ' + JSON.stringify(redactSecrets(prevRes.affected))));
      if (prevRes.diff !== undefined) jsonPre(box.appendChild(document.createElement('div')), prevRes.diff);
      el('studio-confirm-check').checked = false;
      el('studio-confirm-publish').disabled = true;
      el('studio-preview-box').hidden = false;
      setStatus('studios-status', 'Предпросмотр готов. Подтвердите публикацию для применения.');
    } catch (error) {
      if (seq === studiosSeq && host.isAuthenticated()) {
        studioPreview = null;
        el('studio-preview-box').hidden = true;
        setStatus('studios-status', formatError(error), true);
      }
    }
  });

  el('studio-confirm-publish').onclick = () => void runMutation(async () => {
    if (!studioTarget || !studioPreview || !el('studio-confirm-check').checked) return;
    const reason = el('studio-toggle-reason').value.trim();
    if (!reason) {
      setStatus('studios-status', 'Укажите причину изменения.', true);
      return;
    }
    const seq = studiosSeq;
    const cat = studioTarget.category;
    setStatus('studios-status', 'Публикация изменения студии…');
    try {
      const pubBody = {
        preview_id: getPreviewId(studioPreview),
        fingerprint: getPreviewFingerprint(studioPreview),
        expected_revision: getPreviewRevision(studioPreview, studioTarget.revision),
        reason,
      };
      studioOp = opKey(studioOp, pubBody);
      await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(cat) + '/publish', {
        method: 'POST',
        headers: { 'Idempotency-Key': studioOp.key },
        body: studioOp.payload,
      });
      if (seq !== studiosSeq || !host.isAuthenticated()) return;
      resetStudioTogglePanel();
      await loadStudios();
      setStatus('studios-status', `Студия категории ${categoryLabel(cat)} обновлена и опубликована.`);
    } catch (error) {
      if (seq === studiosSeq && host.isAuthenticated()) {
        studioPreview = null;
        el('studio-preview-box').hidden = true;
        el('studio-confirm-check').checked = false;
        el('studio-confirm-publish').disabled = true;
        setStatus('studios-status', formatError(error), true);
      }
    }
  });

  el('studio-discard-btn').onclick = () => void runMutation(async () => {
    if (!studioTarget) return;
    const seq = studiosSeq;
    const cat = studioTarget.category;
    const reason = el('studio-toggle-reason').value.trim() || 'Сброс черновика студии администратором';
    setStatus('studios-status', 'Сброс черновика…');
    try {
      await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(cat) + '/draft', {
        method: 'DELETE',
        body: JSON.stringify({ expected_revision: studioTarget.revision, reason }),
      });
      if (seq !== studiosSeq || !host.isAuthenticated()) return;
      resetStudioTogglePanel();
      await loadStudios();
      setStatus('studios-status', 'Черновик сброшен.');
    } catch (error) {
      if (seq === studiosSeq && host.isAuthenticated()) setStatus('studios-status', formatError(error), true);
    }
  });

  /* ==================== A49-A52 & A56: MODELS & CAPABILITIES ==================== */

  function normalizeFieldType(rawType) {
    const t = String(rawType ?? 'string');
    if (t === 'text' || t === 'textarea') return 'string';
    if (t === 'select') return 'enum';
    if (['string', 'enum', 'integer', 'number', 'boolean', 'files'].includes(t)) return t;
    return 'string';
  }

  function extractFields(schema) {
    if (!schema || typeof schema !== 'object') return [];
    if (Array.isArray(schema.fields)) {
      return schema.fields.map(f => ({
        name: String(f?.name ?? f?.key ?? ''),
        label: String(f?.label ?? f?.title ?? f?.name ?? f?.key ?? ''),
        type: normalizeFieldType(f?.type),
        required: Boolean(f?.required),
        default: f?.default ?? '',
        options: Array.isArray(f?.constraints?.values)
          ? f.constraints.values
          : Array.isArray(f?.values)
            ? f.values
            : Array.isArray(f?.options)
              ? f.options
              : [],
      }));
    }
    if (schema.properties && typeof schema.properties === 'object') {
      const req = new Set(Array.isArray(schema.required) ? schema.required : []);
      return Object.entries(schema.properties).map(([name, prop]) => ({
        name,
        label: String(prop?.label ?? prop?.title ?? name),
        type: (Array.isArray(prop?.values) || Array.isArray(prop?.enum) || Array.isArray(prop?.options) || prop?.type === 'enum')
          ? 'enum'
          : normalizeFieldType(prop?.type),
        required: req.has(name) || Boolean(prop?.required_file),
        default: prop?.default ?? '',
        options: Array.isArray(prop?.values)
          ? prop.values
          : Array.isArray(prop?.enum)
            ? prop.enum
            : Array.isArray(prop?.options)
              ? prop.options
              : [],
      }));
    }
    return [];
  }

  function applyFieldsToSchema(baseSchema, fields) {
    const existingProps = (baseSchema?.properties && typeof baseSchema.properties === 'object') ? baseSchema.properties : {};
    const props = {};
    const req = [];
    for (const f of fields) {
      const key = f.name.trim();
      if (!key) continue;
      const ftype = normalizeFieldType(f.type);
      const prevSpec = existingProps[key] && typeof existingProps[key] === 'object' ? existingProps[key] : {};
      const entry = {
        type: ftype,
        label: f.label || key,
      };
      for (const keep of ['description', 'min_length', 'max_length', 'minimum', 'maximum', 'allowed_mime', 'max_size_bytes', 'min_count', 'max_count', 'required_file', 'incompatible_with', 'adapter_modes']) {
        if (prevSpec[keep] !== undefined) entry[keep] = deepClone(prevSpec[keep]);
      }
      if (ftype === 'enum') {
        entry.values = f.options.length ? f.options : (Array.isArray(prevSpec.values) && prevSpec.values.length ? prevSpec.values : ['default']);
      } else if (ftype === 'files') {
        if (!entry.allowed_mime) entry.allowed_mime = ['image/png', 'image/jpeg'];
        if (!entry.max_size_bytes) entry.max_size_bytes = 5242880;
        if (f.required) entry.required_file = true;
      }
      if (ftype !== 'files' && f.default !== '' && f.default !== undefined && f.default !== null) {
        if (ftype === 'integer') {
          const parsed = Number.parseInt(String(f.default), 10);
          if (Number.isFinite(parsed)) entry.default = parsed;
        } else if (ftype === 'number') {
          const parsed = Number(f.default);
          if (Number.isFinite(parsed)) entry.default = parsed;
        } else if (ftype === 'boolean') {
          entry.default = f.default === true || String(f.default).toLowerCase() === 'true';
        } else {
          entry.default = String(f.default);
        }
      }
      props[key] = entry;
      if (f.required) req.push(key);
    }
    const next = { properties: props, required: req };
    if (Array.isArray(baseSchema?.adapter_modes)) next.adapter_modes = deepClone(baseSchema.adapter_modes);
    return next;
  }

  function renderDynamicFormPreview(container, formPreview, fallbackSchema) {
    container.replaceChildren();
    const fields = Array.isArray(formPreview?.fields)
      ? extractFields(formPreview)
      : extractFields(formPreview ?? fallbackSchema);
    if (!fields.length) {
      container.append(node('p', 'Поля динамической формы не заданы.', 'muted'));
      return;
    }
    for (const f of fields) {
      const wrap = node('div', undefined, 'form-field');
      const previewId = 'cap-prev-field-' + (f.name || Math.random().toString(36).slice(2, 7));
      const label = node('label', (f.label || f.name || 'Поле') + (f.required ? ' *' : ''));
      label.setAttribute('for', previewId);
      wrap.append(label);
      let control;
      if (f.type === 'enum' || f.options.length) {
        control = document.createElement('select');
        for (const opt of f.options) {
          const o = document.createElement('option');
          if (opt && typeof opt === 'object') {
            o.value = String(opt.value ?? opt.id ?? opt.label ?? '');
            o.textContent = String(opt.label ?? opt.value ?? '');
          } else {
            o.value = String(opt);
            o.textContent = String(opt);
          }
          if (String(f.default) === o.value) o.selected = true;
          control.append(o);
        }
      } else if (f.type === 'boolean') {
        control = document.createElement('input');
        control.type = 'checkbox';
        control.checked = Boolean(f.default);
      } else if (f.type === 'integer' || f.type === 'number') {
        control = document.createElement('input');
        control.type = 'number';
        control.value = f.default !== undefined && f.default !== null ? String(f.default) : '';
      } else if (f.type === 'files') {
        control = document.createElement('input');
        control.type = 'file';
        control.disabled = true;
      } else {
        control = document.createElement('input');
        control.type = 'text';
        control.value = String(f.default ?? '');
      }
      control.id = previewId;
      control.dataset.previewField = f.name;
      wrap.append(control);
      container.append(wrap);
    }
    const disabledGen = node('button', 'Запуск генерации отключён (только предпросмотр)');
    disabledGen.type = 'button';
    disabledGen.disabled = true;
    container.append(disabledGen);
  }

  function invalidateCapPreview() {
    capPreview = null;
    if (el('cap-publish-panel')) el('cap-publish-panel').hidden = true;
    if (el('cap-preview-diff')) el('cap-preview-diff').replaceChildren();
    if (el('cap-publish-confirm')) el('cap-publish-confirm').checked = false;
    if (el('cap-publish-btn')) el('cap-publish-btn').disabled = true;
  }

  function markCapDirty() {
    if (!capState) return;
    capState.dirty = true;
    invalidateCapPreview();
    el('cap-preview-btn').disabled = true;
  }

  function renderCapStructuredFields() {
    const hostBox = el('cap-structured-fields');
    hostBox.replaceChildren();
    if (!capState) return;
    const fields = extractFields(capState.schema);
    if (!fields.length) {
      hostBox.append(node('p', 'Нет структурированных полей. Добавьте поле или отредактируйте JSON ниже.', 'muted'));
      return;
    }
    fields.forEach((field, idx) => {
      const row = node('fieldset', undefined, 'r114-field-row');
      row.append(node('legend', `Поле ${idx + 1}: ${field.name || 'новое'}`));

      const syncField = patch => {
        const currentFields = extractFields(capState.schema);
        currentFields[idx] = { ...currentFields[idx], ...patch };
        capState.schema = applyFieldsToSchema(capState.schema, currentFields);
        el('cap-schema-json').value = JSON.stringify(capState.schema, null, 2);
        el('cap-json-error').textContent = '';
        el('cap-save-draft').disabled = false;
        renderDynamicFormPreview(el('cap-form-preview'), null, capState.schema);
        markCapDirty();
      };

      const grid = node('div', undefined, 'r114-field-grid');
      const nameWrap = node('div', undefined, 'form-field');
      const nameId = `cap-f-name-${idx}`;
      const nameLbl = node('label', 'Ключ (name)');
      nameLbl.setAttribute('for', nameId);
      const nameIn = document.createElement('input');
      nameIn.id = nameId;
      nameIn.value = field.name;
      nameIn.dataset.capField = 'name';
      nameIn.oninput = () => syncField({ name: nameIn.value });
      nameWrap.append(nameLbl, nameIn);

      const labelWrap = node('div', undefined, 'form-field');
      const labelId = `cap-f-label-${idx}`;
      const labelLbl = node('label', 'Подпись (label)');
      labelLbl.setAttribute('for', labelId);
      const labelIn = document.createElement('input');
      labelIn.id = labelId;
      labelIn.value = field.label;
      labelIn.dataset.capField = 'label';
      labelIn.oninput = () => syncField({ label: labelIn.value });
      labelWrap.append(labelLbl, labelIn);

      const typeWrap = node('div', undefined, 'form-field');
      const typeId = `cap-f-type-${idx}`;
      const typeLbl = node('label', 'Тип');
      typeLbl.setAttribute('for', typeId);
      const typeSel = document.createElement('select');
      typeSel.id = typeId;
      typeSel.dataset.capField = 'type';
      for (const [val, lbl] of [['string', 'Строка (string)'], ['enum', 'Список (enum)'], ['integer', 'Целое число (integer)'], ['number', 'Число (number)'], ['boolean', 'Флажок (boolean)'], ['files', 'Файлы (files)']]) {
        const opt = document.createElement('option');
        opt.value = val;
        opt.textContent = lbl;
        typeSel.append(opt);
      }
      typeSel.value = normalizeFieldType(field.type);
      typeSel.onchange = () => {
        syncField({ type: typeSel.value });
        renderCapStructuredFields();
      };
      typeWrap.append(typeLbl, typeSel);

      const defWrap = node('div', undefined, 'form-field');
      const defId = `cap-f-def-${idx}`;
      const defLbl = node('label', 'По умолчанию');
      defLbl.setAttribute('for', defId);
      const defIn = document.createElement('input');
      defIn.id = defId;
      defIn.value = field.default === undefined || field.default === null ? '' : String(field.default);
      defIn.dataset.capField = 'default';
      defIn.oninput = () => syncField({ default: defIn.value });
      defWrap.append(defLbl, defIn);

      grid.append(nameWrap, labelWrap, typeWrap, defWrap);

      if (typeSel.value === 'enum') {
        const optWrap = node('div', undefined, 'form-field');
        const optId = `cap-f-opt-${idx}`;
        const optLbl = node('label', 'Варианты (через запятую)');
        optLbl.setAttribute('for', optId);
        const optIn = document.createElement('input');
        optIn.id = optId;
        optIn.dataset.capField = 'options';
        optIn.value = field.options.map(o => (o && typeof o === 'object' ? (o.value ?? o.label ?? '') : String(o))).join(', ');
        optIn.oninput = () => syncField({
          options: optIn.value.split(',').map(s => s.trim()).filter(Boolean),
        });
        optWrap.append(optLbl, optIn);
        grid.append(optWrap);
      }

      const reqLabel = document.createElement('label');
      const reqIn = document.createElement('input');
      reqIn.type = 'checkbox';
      reqIn.checked = field.required;
      reqIn.onchange = () => syncField({ required: reqIn.checked });
      reqLabel.append(reqIn, document.createTextNode(' Обязательное поле'));

      const removeBtn = node('button', 'Удалить поле');
      removeBtn.type = 'button';
      removeBtn.onclick = () => {
        const currentFields = extractFields(capState.schema);
        currentFields.splice(idx, 1);
        capState.schema = applyFieldsToSchema(capState.schema, currentFields);
        el('cap-schema-json').value = JSON.stringify(capState.schema, null, 2);
        renderCapStructuredFields();
        renderDynamicFormPreview(el('cap-form-preview'), null, capState.schema);
        markCapDirty();
      };

      row.append(grid, reqLabel, removeBtn);
      hostBox.append(row);
    });
  }

  function resetModelCard() {
    modelCurrent = null;
    visPreview = null;
    capState = null;
    capPreview = null;
    capOp = null;
    capHistoryCursor = null;
    capRollbackTarget = null;
    capRollbackOp = null;
    if (el('model-card')) el('model-card').hidden = true;
    for (const id of ['model-detail', 'model-visibility-preview-details', 'cap-structured-fields', 'cap-form-preview', 'cap-preview-diff', 'model-cap-history']) {
      el(id)?.replaceChildren();
    }
    for (const id of ['model-visibility-current', 'cap-meta', 'cap-json-error', 'model-cap-rollback-summary']) {
      if (el(id)) el(id).textContent = '';
    }
    for (const id of ['model-visibility-reason', 'cap-schema-json', 'cap-reason', 'cap-rollback-reason']) {
      if (el(id)) el(id).value = '';
    }
    for (const id of ['model-visibility-confirm-check', 'cap-publish-confirm', 'cap-rollback-confirm-check']) {
      if (el(id)) el(id).checked = false;
    }
    for (const id of ['model-visibility-preview-box', 'cap-publish-panel', 'model-cap-rollback-panel', 'model-cap-history-more', 'cap-discard-btn']) {
      if (el(id)) el(id).hidden = true;
    }
    if (el('cap-preview-btn')) el('cap-preview-btn').disabled = true;
    if (el('cap-publish-btn')) el('cap-publish-btn').disabled = true;
    if (el('model-visibility-confirm-btn')) el('model-visibility-confirm-btn').disabled = true;
    if (el('cap-rollback-confirm-btn')) el('cap-rollback-confirm-btn').disabled = true;
  }

  async function loadModels(append = false) {
    if (!host.isAuthenticated()) {
      setStatus('models-status', 'Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++modelsSeq;
    setStatus('models-status', 'Загрузка моделей…');
    try {
      const qs = new URLSearchParams({ limit: '20' });
      const cat = el('models-category').value;
      if (cat) qs.set('category', cat);
      if (append && modelsCursor) qs.set('cursor', modelsCursor);
      const data = await host.adminRequest('/api/v1/admin/models?' + qs);
      if (seq !== modelsSeq || !host.isAuthenticated() || host.getRoute() !== 'models') return;
      const list = el('models-list');
      if (!append) list.replaceChildren();
      const items = data.items ?? [];
      if (!append && !items.length) {
        list.append(node('p', 'Моделей в выбранной категории пока нет.', 'muted'));
      }
      for (const item of items) {
        const card = node('button', undefined, 'card r114-model-item');
        card.type = 'button';
        card.dataset.bindingId = item.binding_id;
        const title = item.display_name ?? item.title ?? item.model_id ?? item.binding_id;
        card.append(node('strong', title));
        card.append(node('span', `Провайдер: ${item.provider ?? 'н/д'} · binding_id: ${item.binding_id}`, 'muted'));
        card.append(node(
          'span',
          `Модель: ${item.model_id ?? 'н/д'} · ${categoryLabel(item.category)} · операция: ${item.operation ?? 'н/д'}`,
        ));
        card.append(node(
          'span',
          `Видимость: ${visLabel(item.visibility)} · провайдер: ${item.provider_enabled ? 'включён' : 'отключён'} · автоутверждение: ${item.allow_auto_approve ? 'да' : 'отключено (false)'}`,
          'muted',
        ));
        card.onclick = () => void openModel(item.binding_id);
        list.append(card);
      }
      modelsCursor = data.next_cursor ?? null;
      el('models-more').hidden = !modelsCursor;
      setStatus('models-status', `Загружено моделей: ${items.length}. Выберите модель для карточки, видимости и capability-схемы.`);
    } catch (error) {
      if (seq === modelsSeq && host.isAuthenticated()) setStatus('models-status', formatError(error), true);
    }
  }

  async function loadCapabilityHistory(bindingId, append = false) {
    const seq = modelsSeq;
    const qs = new URLSearchParams({ limit: '20' });
    if (append && capHistoryCursor) qs.set('cursor', capHistoryCursor);
    const data = await host.adminRequest('/api/v1/admin/models/' + encodeURIComponent(bindingId) + '/capabilities/versions?' + qs);
    if (seq !== modelsSeq || !host.isAuthenticated()) return;
    const box = el('model-cap-history');
    if (!append) box.replaceChildren();
    const items = data.items ?? [];
    if (!append && !items.length) box.append(node('p', 'Сохранённых версий capability-схемы пока нет.', 'muted'));
    for (const v of items) {
      const verId = v.id ?? v.version_id ?? v.revision;
      const art = node('article', undefined, 'r114-history-item');
      art.append(node('p', `Версия ${v.revision ?? verId} · ${v.state ?? 'н/д'} · ${v.created_at ?? 'дата н/д'} · ${v.reason ?? ''}`));
      const det = document.createElement('details');
      det.append(node('summary', 'Схема и метаданные'));
      jsonPre(det.appendChild(document.createElement('div')), v);
      art.append(det);
      const rbBtn = node('button', `Подготовить откат к версии ${v.revision ?? verId}`);
      rbBtn.type = 'button';
      rbBtn.onclick = () => {
        capRollbackTarget = v;
        el('model-cap-rollback-summary').textContent = `Откат capability-схемы к версии ${v.revision ?? verId} (${verId}). Будет создана новая опубликованная версия.`;
        el('cap-rollback-reason').value = '';
        el('cap-rollback-confirm-check').checked = false;
        el('cap-rollback-confirm-btn').disabled = true;
        el('model-cap-rollback-panel').hidden = false;
        el('cap-rollback-reason').focus();
      };
      art.append(rbBtn);
      box.append(art);
    }
    if (!append && Array.isArray(data.audit) && data.audit.length) {
      const auditDet = document.createElement('details');
      auditDet.append(node('summary', 'Журнал изменений'));
      for (const ev of data.audit) {
        auditDet.append(node('p', `${ev.action ?? 'event'} · ${ev.created_at ?? ''} · ${ev.reason ?? ''} · автор ${ev.actor_id ?? 'н/д'}`));
      }
      box.append(auditDet);
    }
    capHistoryCursor = data.next_cursor ?? null;
    el('model-cap-history-more').hidden = !capHistoryCursor;
  }

  async function openModel(bindingId) {
    if (!host.isAuthenticated()) return;
    const seq = ++modelsSeq;
    setStatus('models-status', `Загрузка карточки модели ${bindingId}…`);
    try {
      const [model, caps] = await Promise.all([
        host.adminRequest('/api/v1/admin/models/' + encodeURIComponent(bindingId)),
        host.adminRequest('/api/v1/admin/models/' + encodeURIComponent(bindingId) + '/capabilities'),
      ]);
      if (seq !== modelsSeq || !host.isAuthenticated()) return;
      modelCurrent = model;
      visPreview = null;
      capPreview = null;
      capOp = null;
      capRollbackTarget = null;
      capHistoryCursor = null;

      el('model-card-title').textContent = `${model.display_name ?? model.title ?? model.model_id} · ${model.provider}`;
      const det = el('model-detail');
      det.replaceChildren();
      det.append(node('p', `Провайдер: ${model.provider ?? 'н/д'} · binding_id: ${model.binding_id}`));
      det.append(node('p', `ID модели: ${model.model_id ?? 'н/д'} · операция: ${model.operation ?? 'н/д'} · категория: ${categoryLabel(model.category)}`));
      det.append(node('p', `Провайдер включён: ${model.provider_enabled ? 'да' : 'нет'} · allow_auto_approve: ${String(model.allow_auto_approve ?? false)}`));
      det.append(node('p', `Версия видимости: ${model.visibility_version ?? '0'} · версия capability: ${caps.published_version ?? model.capability_version ?? 'нет'} (рев. ${caps.revision ?? model.capability_revision ?? '0'})`));

      const visible = isVisibleState(model);
      el('model-visibility-current').textContent = `Текущая видимость: ${visible ? 'Видима' : 'Скрыта'} · ревизия видимости: ${model.visibility_version ?? '0'}`;
      el('model-visibility-preview-btn').textContent = visible ? 'Предпросмотр скрытия модели' : 'Предпросмотр показа модели';
      el('model-visibility-reason').value = '';
      el('model-visibility-preview-box').hidden = true;
      el('model-visibility-preview-details').replaceChildren();
      el('model-visibility-confirm-check').checked = false;
      el('model-visibility-confirm-btn').disabled = true;

      const activeSchema = deepClone(caps.draft_schema ?? caps.input_schema ?? { properties: {}, required: [] });
      capState = {
        bindingId: model.binding_id,
        publishedVersion: caps.published_version ?? null,
        draftVersion: caps.draft_version ?? null,
        revision: String(caps.revision ?? model.capability_revision ?? '0'),
        schema: activeSchema,
        dirty: false,
      };
      el('cap-meta').textContent =
        `Опубликована: ${capState.publishedVersion ?? 'нет'} · черновик: ${capState.draftVersion ?? 'нет'} · ревизия: ${capState.revision}`;
      el('cap-schema-json').value = JSON.stringify(activeSchema, null, 2);
      el('cap-json-error').textContent = '';
      el('cap-reason').value = '';
      el('cap-save-draft').disabled = false;
      el('cap-preview-btn').disabled = !capState.draftVersion;
      el('cap-discard-btn').hidden = !capState.draftVersion;
      invalidateCapPreview();
      renderCapStructuredFields();
      renderDynamicFormPreview(el('cap-form-preview'), caps.form_preview ?? null, activeSchema);
      el('model-cap-rollback-panel').hidden = true;

      await loadCapabilityHistory(model.binding_id, false);
      if (seq !== modelsSeq || !host.isAuthenticated()) return;
      el('model-card').hidden = false;
      setStatus('models-status', `Карточка модели ${model.binding_id} загружена.`);
    } catch (error) {
      if (seq === modelsSeq && host.isAuthenticated()) setStatus('models-status', formatError(error), true);
    }
  }

  el('models-category').onchange = () => {
    modelsCursor = null;
    resetModelCard();
    void loadModels(false);
  };
  el('models-reload').onclick = () => {
    modelsCursor = null;
    void loadModels(false);
  };
  el('models-more').onclick = () => void loadModels(true);

  el('model-visibility-confirm-check').onchange = () => {
    el('model-visibility-confirm-btn').disabled = !el('model-visibility-confirm-check').checked || !visPreview;
  };
  el('model-visibility-cancel-btn').onclick = () => {
    visPreview = null;
    el('model-visibility-preview-box').hidden = true;
    el('model-visibility-confirm-check').checked = false;
    el('model-visibility-confirm-btn').disabled = true;
  };
  el('model-visibility-preview-btn').onclick = () => void runMutation(async () => {
    if (!modelCurrent) return;
    const reason = el('model-visibility-reason').value.trim();
    if (!reason) {
      setStatus('models-status', 'Укажите причину изменения видимости модели.', true);
      el('model-visibility-reason').focus();
      return;
    }
    const seq = modelsSeq;
    const bindingId = modelCurrent.binding_id;
    const desiredVisible = !isVisibleState(modelCurrent);
    const expectedRevision = String(modelCurrent.visibility_version ?? modelCurrent.revision ?? '0');
    setStatus('models-status', 'Подготовка предпросмотра видимости…');
    try {
      const res = await host.adminRequest('/api/v1/admin/models/' + encodeURIComponent(bindingId) + '/visibility/preview', {
        method: 'POST',
        body: JSON.stringify({ visible: desiredVisible, expected_revision: expectedRevision, reason }),
      });
      if (seq !== modelsSeq || !host.isAuthenticated()) return;
      visPreview = { ...res, desiredVisible, expectedRevision };
      const box = el('model-visibility-preview-details');
      box.replaceChildren();
      box.append(node('p', `Текущая видимость: ${visLabel(res.visibility ?? modelCurrent.visibility)} → Новая: ${visLabel(res.desired_visibility ?? desiredVisible)}`));
      box.append(node('p', `Версия видимости: ${res.version ?? expectedRevision}`));
      el('model-visibility-confirm-check').checked = false;
      el('model-visibility-confirm-btn').disabled = true;
      el('model-visibility-preview-box').hidden = false;
      setStatus('models-status', 'Предпросмотр видимости готов. Подтвердите изменение.');
    } catch (error) {
      if (seq === modelsSeq && host.isAuthenticated()) setStatus('models-status', formatError(error), true);
    }
  });

  el('model-visibility-confirm-btn').onclick = () => void runMutation(async () => {
    if (!modelCurrent || !visPreview || !el('model-visibility-confirm-check').checked) return;
    const seq = modelsSeq;
    const bindingId = modelCurrent.binding_id;
    setStatus('models-status', 'Подтверждение видимости модели…');
    try {
      await host.adminRequest('/api/v1/admin/models/' + encodeURIComponent(bindingId) + '/visibility/confirm', {
        method: 'POST',
        body: JSON.stringify({
          visible: visPreview.desiredVisible,
          expected_revision: String(visPreview.version ?? visPreview.expectedRevision),
          request_id: visPreview.request_id ?? crypto.randomUUID(),
        }),
      });
      if (seq !== modelsSeq || !host.isAuthenticated()) return;
      await openModel(bindingId);
      await loadModels(false);
      setStatus('models-status', `Видимость модели ${bindingId} обновлена.`);
    } catch (error) {
      if (seq === modelsSeq && host.isAuthenticated()) {
        visPreview = null;
        el('model-visibility-preview-box').hidden = true;
        el('model-visibility-confirm-check').checked = false;
        el('model-visibility-confirm-btn').disabled = true;
        setStatus('models-status', formatError(error), true);
      }
    }
  });

  el('cap-add-field').onclick = () => {
    if (!capState) return;
    const currentFields = extractFields(capState.schema);
    currentFields.push({
      name: 'param_' + (currentFields.length + 1),
      label: 'Новый параметр ' + (currentFields.length + 1),
      type: 'string',
      required: false,
      default: '',
      options: [],
    });
    capState.schema = applyFieldsToSchema(capState.schema, currentFields);
    el('cap-schema-json').value = JSON.stringify(capState.schema, null, 2);
    el('cap-json-error').textContent = '';
    el('cap-save-draft').disabled = false;
    renderCapStructuredFields();
    renderDynamicFormPreview(el('cap-form-preview'), null, capState.schema);
    markCapDirty();
  };

  el('cap-schema-json').oninput = () => {
    if (!capState) return;
    markCapDirty();
    try {
      const parsed = JSON.parse(el('cap-schema-json').value);
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw Error('Схема должна быть JSON-объектом.');
      }
      capState.schema = parsed;
      el('cap-json-error').textContent = '';
      el('cap-save-draft').disabled = false;
      renderCapStructuredFields();
      renderDynamicFormPreview(el('cap-form-preview'), null, capState.schema);
    } catch (error) {
      el('cap-json-error').textContent = 'Некорректный JSON: ' + error.message;
      el('cap-save-draft').disabled = true;
    }
  };

  el('cap-save-draft').onclick = () => void runMutation(async () => {
    if (!capState) return;
    const reason = el('cap-reason').value.trim();
    if (!reason) {
      setStatus('models-status', 'Укажите причину изменения capability-схемы.', true);
      el('cap-reason').focus();
      return;
    }
    let schemaObj;
    try {
      schemaObj = JSON.parse(el('cap-schema-json').value);
    } catch (error) {
      el('cap-json-error').textContent = 'Некорректный JSON: ' + error.message;
      return;
    }
    const seq = modelsSeq;
    const bindingId = capState.bindingId;
    setStatus('models-status', 'Сохранение черновика capability-схемы…');
    try {
      const body = { schema: schemaObj, expected_revision: capState.revision, reason };
      capOp = opKey(capOp, body);
      const res = await host.adminRequest('/api/v1/admin/models/' + encodeURIComponent(bindingId) + '/capabilities/draft', {
        method: 'PUT',
        headers: { 'Idempotency-Key': capOp.key },
        body: capOp.payload,
      });
      if (seq !== modelsSeq || !host.isAuthenticated()) return;
      capState.revision = String(res.revision ?? capState.revision);
      capState.draftVersion = getDraftVersionId(res) ?? capState.draftVersion ?? 'draft';
      capState.schema = deepClone(res.schema ?? schemaObj);
      capState.dirty = false;
      el('cap-schema-json').value = JSON.stringify(capState.schema, null, 2);
      el('cap-meta').textContent =
        `Опубликована: ${capState.publishedVersion ?? 'нет'} · черновик: ${capState.draftVersion} · ревизия: ${capState.revision}`;
      el('cap-preview-btn').disabled = false;
      el('cap-discard-btn').hidden = false;
      renderCapStructuredFields();
      renderDynamicFormPreview(el('cap-form-preview'), res.form_preview ?? null, capState.schema);
      setStatus('models-status', 'Черновик capability-схемы сохранён. Выполните предпросмотр перед публикацией.');
    } catch (error) {
      if (seq === modelsSeq && host.isAuthenticated()) setStatus('models-status', formatError(error), true);
    }
  });

  el('cap-preview-btn').onclick = () => void runMutation(async () => {
    if (!capState || !capState.draftVersion || capState.dirty) return;
    const seq = modelsSeq;
    const bindingId = capState.bindingId;
    setStatus('models-status', 'Проверка capability-схемы и предпросмотр…');
    try {
      const res = await host.adminRequest('/api/v1/admin/models/' + encodeURIComponent(bindingId) + '/capabilities/preview', {
        method: 'POST',
        body: JSON.stringify({ draft_version: capState.draftVersion, expected_revision: capState.revision }),
      });
      if (seq !== modelsSeq || !host.isAuthenticated()) return;
      capPreview = res;
      if (res.form_preview) renderDynamicFormPreview(el('cap-form-preview'), res.form_preview, capState.schema);
      const diffBox = el('cap-preview-diff');
      diffBox.replaceChildren();
      diffBox.append(node('p', `Preview ID: ${getPreviewId(res) ?? 'н/д'} · ревизия ${getPreviewRevision(res, capState.revision)}`));
      if (Array.isArray(res.affected_categories)) {
        diffBox.append(node('p', 'Затронутые категории: ' + (res.affected_categories.join(', ') || 'нет')));
      }
      if (res.diff !== undefined) jsonPre(diffBox.appendChild(document.createElement('div')), res.diff);
      el('cap-publish-confirm').checked = false;
      el('cap-publish-btn').disabled = true;
      el('cap-publish-panel').hidden = false;
      setStatus('models-status', 'Предпросмотр capability-схемы готов. Генерация не запускалась.');
    } catch (error) {
      if (seq === modelsSeq && host.isAuthenticated()) {
        invalidateCapPreview();
        setStatus('models-status', formatError(error), true);
      }
    }
  });

  el('cap-publish-confirm').onchange = () => {
    el('cap-publish-btn').disabled = !el('cap-publish-confirm').checked || !capPreview || capState?.dirty;
  };

  el('cap-publish-btn').onclick = () => void runMutation(async () => {
    if (!capState || !capPreview || !el('cap-publish-confirm').checked || capState.dirty) return;
    const reason = el('cap-reason').value.trim();
    if (!reason) {
      setStatus('models-status', 'Укажите причину публикации capability-схемы.', true);
      el('cap-reason').focus();
      return;
    }
    const seq = modelsSeq;
    const bindingId = capState.bindingId;
    setStatus('models-status', 'Публикация capability-схемы…');
    try {
      const body = {
        preview_id: getPreviewId(capPreview),
        fingerprint: getPreviewFingerprint(capPreview),
        expected_revision: getPreviewRevision(capPreview, capState.revision),
        reason,
      };
      capOp = opKey(capOp, body);
      await host.adminRequest('/api/v1/admin/models/' + encodeURIComponent(bindingId) + '/capabilities/publish', {
        method: 'POST',
        headers: { 'Idempotency-Key': capOp.key },
        body: capOp.payload,
      });
      if (seq !== modelsSeq || !host.isAuthenticated()) return;
      await openModel(bindingId);
      await loadModels(false);
      setStatus('models-status', `Capability-схема модели ${bindingId} опубликована.`);
    } catch (error) {
      if (seq === modelsSeq && host.isAuthenticated()) {
        invalidateCapPreview();
        setStatus('models-status', formatError(error), true);
      }
    }
  });

  el('cap-discard-btn').onclick = () => void runMutation(async () => {
    if (!capState || !capState.draftVersion) return;
    const seq = modelsSeq;
    const bindingId = capState.bindingId;
    const reason = el('cap-reason').value.trim() || 'Сброс черновика capability-схемы администратором';
    setStatus('models-status', 'Сброс черновика capability-схемы…');
    try {
      await host.adminRequest('/api/v1/admin/models/' + encodeURIComponent(bindingId) + '/capabilities/draft', {
        method: 'DELETE',
        body: JSON.stringify({ expected_revision: capState.revision, reason }),
      });
      if (seq !== modelsSeq || !host.isAuthenticated()) return;
      await openModel(bindingId);
      setStatus('models-status', 'Черновик capability-схемы сброшен.');
    } catch (error) {
      if (seq === modelsSeq && host.isAuthenticated()) setStatus('models-status', formatError(error), true);
    }
  });

  el('cap-rollback-confirm-check').onchange = () => {
    el('cap-rollback-confirm-btn').disabled = !el('cap-rollback-confirm-check').checked || !capRollbackTarget;
  };
  el('cap-rollback-cancel-btn').onclick = () => {
    capRollbackTarget = null;
    el('model-cap-rollback-panel').hidden = true;
    el('cap-rollback-confirm-check').checked = false;
    el('cap-rollback-confirm-btn').disabled = true;
  };
  el('cap-rollback-confirm-btn').onclick = () => void runMutation(async () => {
    if (!capState || !capRollbackTarget || !el('cap-rollback-confirm-check').checked) return;
    const reason = el('cap-rollback-reason').value.trim();
    if (!reason) {
      setStatus('models-status', 'Укажите причину отката capability-схемы.', true);
      el('cap-rollback-reason').focus();
      return;
    }
    const seq = modelsSeq;
    const bindingId = capState.bindingId;
    const sourceVersion = capRollbackTarget.id ?? capRollbackTarget.version_id ?? String(capRollbackTarget.revision);
    setStatus('models-status', 'Выполнение отката capability-схемы…');
    try {
      const body = { source_version: sourceVersion, expected_revision: capState.revision, reason };
      capRollbackOp = opKey(capRollbackOp, body);
      await host.adminRequest('/api/v1/admin/models/' + encodeURIComponent(bindingId) + '/capabilities/rollback', {
        method: 'POST',
        headers: { 'Idempotency-Key': capRollbackOp.key },
        body: capRollbackOp.payload,
      });
      if (seq !== modelsSeq || !host.isAuthenticated()) return;
      await openModel(bindingId);
      setStatus('models-status', `Выполнен откат capability-схемы к версии ${sourceVersion}.`);
    } catch (error) {
      if (seq === modelsSeq && host.isAuthenticated()) setStatus('models-status', formatError(error), true);
    }
  });
  el('model-cap-history-more').onclick = () => {
    if (modelCurrent) void loadCapabilityHistory(modelCurrent.binding_id, true).catch(err => setStatus('models-status', formatError(err), true));
  };

  /* ==================== A53-A56: CATEGORY ROUTES ==================== */

  function invalidateRoutePreview() {
    routePreview = null;
    if (el('route-preview-panel')) el('route-preview-panel').hidden = true;
    if (el('route-preview-details')) el('route-preview-details').replaceChildren();
    if (el('route-publish-confirm')) el('route-publish-confirm').checked = false;
    if (el('route-publish-btn')) el('route-publish-btn').disabled = true;
  }

  function markRouteDirty() {
    if (!routeCurrent) return;
    routeCurrent.dirty = true;
    invalidateRoutePreview();
    el('route-preview-btn').disabled = true;
  }

  function resetRouteEditor() {
    routeCurrent = null;
    routePreview = null;
    routeOp = null;
    routeHistoryCursor = null;
    routeRollbackTarget = null;
    routeRollbackOp = null;
    if (el('route-editor')) el('route-editor').hidden = true;
    for (const id of ['route-meta', 'route-bindings', 'route-preview-details', 'route-history']) {
      el(id)?.replaceChildren();
    }
    if (el('route-rollback-summary')) el('route-rollback-summary').textContent = '';
    for (const id of ['route-reason', 'route-rollback-reason']) {
      if (el(id)) el(id).value = '';
    }
    for (const id of ['route-enabled', 'route-publish-confirm', 'route-rollback-confirm-check']) {
      if (el(id)) el(id).checked = false;
    }
    for (const id of ['route-preview-panel', 'route-rollback-panel', 'route-history-more', 'route-discard-btn']) {
      if (el(id)) el(id).hidden = true;
    }
    if (el('route-preview-btn')) el('route-preview-btn').disabled = true;
    if (el('route-publish-btn')) el('route-publish-btn').disabled = true;
    if (el('route-rollback-confirm-btn')) el('route-rollback-confirm-btn').disabled = true;
  }

  function renderRouteBindings() {
    const box = el('route-bindings');
    box.replaceChildren();
    if (!routeCurrent) return;
    if (!routeCurrent.bindings.length) {
      box.append(node('p', 'В этой категории пока нет привязанных моделей.', 'muted'));
      return;
    }
    routeCurrent.bindings.forEach((b, idx) => {
      const row = node('div', undefined, 'r114-binding-row');
      row.dataset.bindingId = b.binding_id;
      const info = node('div', undefined, 'r114-binding-info');
      info.append(node('strong', `#${idx + 1} · ${b.display_name ?? b.model_id ?? b.binding_id}`));
      info.append(node('span', `Провайдер: ${b.provider ?? 'н/д'} · binding_id: ${b.binding_id}`, 'muted'));
      info.append(node(
        'span',
        `${b.enabled === false ? 'Отключена' : 'Включена'} · ${b.compatible === false ? 'Несовместима' : 'Совместима'}`,
        'muted',
      ));
      const controls = node('div', undefined, 'actions');
      const upBtn = node('button', '↑ Выше');
      upBtn.type = 'button';
      upBtn.disabled = idx === 0;
      upBtn.setAttribute('aria-label', `Выше ${b.display_name ?? b.binding_id}`);
      upBtn.onclick = () => {
        if (idx === 0) return;
        const arr = routeCurrent.bindings;
        [arr[idx - 1], arr[idx]] = [arr[idx], arr[idx - 1]];
        markRouteDirty();
        renderRouteBindings();
      };
      const downBtn = node('button', '↓ Ниже');
      downBtn.type = 'button';
      downBtn.disabled = idx === routeCurrent.bindings.length - 1;
      downBtn.setAttribute('aria-label', `Ниже ${b.display_name ?? b.binding_id}`);
      downBtn.onclick = () => {
        if (idx >= routeCurrent.bindings.length - 1) return;
        const arr = routeCurrent.bindings;
        [arr[idx], arr[idx + 1]] = [arr[idx + 1], arr[idx]];
        markRouteDirty();
        renderRouteBindings();
      };
      controls.append(upBtn, downBtn);
      row.append(info, controls);
      box.append(row);
    });
  }

  async function loadRoutes(append = false) {
    if (!host.isAuthenticated()) {
      setStatus('routes-status', 'Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++routesSeq;
    setStatus('routes-status', 'Загрузка маршрутов категорий…');
    try {
      const qs = new URLSearchParams({ limit: '20' });
      if (append && routesCursor) qs.set('cursor', routesCursor);
      const data = await host.adminRequest('/api/v1/admin/routes?' + qs);
      if (seq !== routesSeq || !host.isAuthenticated() || host.getRoute() !== 'routes') return;
      const list = el('routes-list');
      if (!append) list.replaceChildren();
      const items = data.items ?? [];
      if (!append && !items.length) list.append(node('p', 'Маршруты категорий пока не настроены.', 'muted'));
      for (const item of items) {
        const btn = node('button', undefined, 'card r114-model-item');
        btn.type = 'button';
        btn.dataset.routeCategory = item.category;
        btn.append(node('strong', categoryLabel(item.category)));
        btn.append(node(
          'span',
          `Студия: ${item.enabled ? 'Включена' : 'Отключена'} · политика: ${policyLabel(item.selection_policy)} · ревизия: ${item.revision ?? '0'}`,
        ));
        btn.append(node(
          'span',
          `Моделей: ${(item.bindings ?? []).length}${item.draft_id || item.draft ? ' · есть черновик' : ''}`,
          'muted',
        ));
        btn.onclick = () => void openRoute(item.category);
        list.append(btn);
      }
      routesCursor = data.next_cursor ?? null;
      el('routes-more').hidden = !routesCursor;
      setStatus('routes-status', 'Маршруты категорий загружены.');
    } catch (error) {
      if (seq === routesSeq && host.isAuthenticated()) setStatus('routes-status', formatError(error), true);
    }
  }

  async function loadRouteHistory(category, append = false) {
    const seq = routesSeq;
    const qs = new URLSearchParams({ limit: '20' });
    if (append && routeHistoryCursor) qs.set('cursor', routeHistoryCursor);
    const data = await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(category) + '/versions?' + qs);
    if (seq !== routesSeq || !host.isAuthenticated()) return;
    const box = el('route-history');
    if (!append) box.replaceChildren();
    const items = data.items ?? [];
    if (!append && !items.length) box.append(node('p', 'История версий маршрута пока пуста.', 'muted'));
    for (const v of items) {
      const verId = v.id ?? v.version_id ?? v.revision;
      const art = node('article', undefined, 'r114-history-item');
      art.append(node('p', `Версия ${v.revision ?? verId} · ${v.state ?? 'н/д'} · политика ${policyLabel(v.selection_policy)} · ${v.created_at ?? 'дата н/д'} · ${v.reason ?? ''}`));
      const det = document.createElement('details');
      det.append(node('summary', 'Параметры версии маршрута'));
      jsonPre(det.appendChild(document.createElement('div')), v);
      art.append(det);
      const rbBtn = node('button', `Подготовить откат к версии ${v.revision ?? verId}`);
      rbBtn.type = 'button';
      rbBtn.onclick = () => {
        routeRollbackTarget = v;
        el('route-rollback-summary').textContent = `Откат маршрута ${categoryLabel(category)} к версии ${v.revision ?? verId} (${verId}). Будет создана новая опубликованная версия.`;
        el('route-rollback-reason').value = '';
        el('route-rollback-confirm-check').checked = false;
        el('route-rollback-confirm-btn').disabled = true;
        el('route-rollback-panel').hidden = false;
        el('route-rollback-reason').focus();
      };
      art.append(rbBtn);
      box.append(art);
    }
    if (!append && Array.isArray(data.audit) && data.audit.length) {
      const auditDet = document.createElement('details');
      auditDet.append(node('summary', 'Журнал изменений'));
      for (const ev of data.audit) {
        auditDet.append(node('p', `${ev.action ?? 'event'} · ${ev.created_at ?? ''} · ${ev.reason ?? ''} · автор ${ev.actor_id ?? 'н/д'}`));
      }
      box.append(auditDet);
    }
    routeHistoryCursor = data.next_cursor ?? null;
    el('route-history-more').hidden = !routeHistoryCursor;
  }

  async function openRoute(category) {
    if (!host.isAuthenticated()) return;
    const seq = ++routesSeq;
    setStatus('routes-status', `Загрузка маршрута ${category}…`);
    try {
      const detail = await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(category));
      if (seq !== routesSeq || !host.isAuthenticated()) return;
      const draftObj = detail.draft?.payload ?? detail.draft ?? null;
      const source = draftObj ?? detail.payload ?? detail.version ?? {};
      const enabled = Boolean(source.enabled ?? detail.studio_enabled ?? detail.version?.enabled);
      const policy = String(source.selection_policy ?? detail.version?.selection_policy ?? 'deterministic_priority');
      const rev = String(detail.revision ?? detail.version?.revision ?? '0');
      const draftVersion = detail.draft?.id ?? detail.draft_id ?? null;

      routeCurrent = {
        category,
        detail,
        revision: rev,
        draftVersion,
        bindings: buildOrderedBindings(detail),
        dirty: false,
      };
      routePreview = null;
      routeOp = null;
      routeHistoryCursor = null;
      routeRollbackTarget = null;

      el('route-editor-title').textContent = `Маршрут категории: ${categoryLabel(category)}`;
      const meta = el('route-meta');
      meta.replaceChildren();
      meta.append(node('p', `Опубликовано: ${detail.version?.id ?? 'нет'} · ревизия ${rev} · config_hash: ${detail.version?.config_hash ?? 'н/д'}`));
      if (detail.version?.allow_paid_fallback_after_unknown !== undefined) {
        meta.append(node('p', `Откат после unknown: ${detail.version.allow_paid_fallback_after_unknown ? 'разрешён' : 'запрещён'}`));
      }
      if (detail.draft || detail.draft_id) {
        meta.append(node('p', 'Загружен сохранённый черновик маршрута.', 'notice'));
      }

      el('route-enabled').checked = enabled;
      const policySelect = el('route-policy');
      if (![...policySelect.options].some(o => o.value === policy)) {
        const opt = document.createElement('option');
        opt.value = policy;
        opt.textContent = policy;
        policySelect.append(opt);
      }
      policySelect.value = policy;
      el('route-reason').value = '';
      el('route-preview-btn').disabled = !draftVersion;
      el('route-discard-btn').hidden = !(detail.draft || detail.draft_id);
      invalidateRoutePreview();
      el('route-rollback-panel').hidden = true;
      renderRouteBindings();

      await loadRouteHistory(category, false);
      if (seq !== routesSeq || !host.isAuthenticated()) return;
      el('route-editor').hidden = false;
      setStatus('routes-status', `Маршрут ${categoryLabel(category)} загружен.`);
    } catch (error) {
      if (seq === routesSeq && host.isAuthenticated()) setStatus('routes-status', formatError(error), true);
    }
  }

  el('routes-reload').onclick = () => {
    routesCursor = null;
    void loadRoutes(false);
  };
  el('routes-more').onclick = () => void loadRoutes(true);
  el('routes-open-studios').onclick = () => host.navigateAdmin('studios');
  el('route-enabled').onchange = () => markRouteDirty();
  el('route-policy').onchange = () => markRouteDirty();

  el('route-save-draft').onclick = () => void runMutation(async () => {
    if (!routeCurrent) return;
    const reason = el('route-reason').value.trim();
    if (!reason) {
      setStatus('routes-status', 'Укажите причину изменения маршрута.', true);
      el('route-reason').focus();
      return;
    }
    const seq = routesSeq;
    const cat = routeCurrent.category;
    setStatus('routes-status', 'Сохранение черновика маршрута…');
    try {
      const body = {
        enabled: el('route-enabled').checked,
        selection_policy: el('route-policy').value,
        ordered_binding_ids: routeCurrent.bindings.map(b => b.binding_id),
        expected_revision: routeCurrent.revision,
        reason,
      };
      routeOp = opKey(routeOp, body);
      const res = await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(cat) + '/draft', {
        method: 'PUT',
        headers: { 'Idempotency-Key': routeOp.key },
        body: routeOp.payload,
      });
      if (seq !== routesSeq || !host.isAuthenticated()) return;
      routeCurrent.revision = String(res.revision ?? routeCurrent.revision);
      routeCurrent.draftVersion = getDraftVersionId(res) ?? routeCurrent.draftVersion ?? 'draft';
      routeCurrent.dirty = false;
      el('route-preview-btn').disabled = false;
      el('route-discard-btn').hidden = false;
      setStatus('routes-status', `Черновик маршрута сохранён (рев. ${routeCurrent.revision}). Выполните предпросмотр.`);
    } catch (error) {
      if (seq === routesSeq && host.isAuthenticated()) setStatus('routes-status', formatError(error), true);
    }
  });

  el('route-preview-btn').onclick = () => void runMutation(async () => {
    if (!routeCurrent || !routeCurrent.draftVersion || routeCurrent.dirty) return;
    const seq = routesSeq;
    const cat = routeCurrent.category;
    setStatus('routes-status', 'Подготовка предпросмотра маршрута…');
    try {
      const res = await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(cat) + '/preview', {
        method: 'POST',
        body: JSON.stringify({ draft_version: routeCurrent.draftVersion, expected_revision: routeCurrent.revision }),
      });
      if (seq !== routesSeq || !host.isAuthenticated()) return;
      routePreview = res;
      const box = el('route-preview-details');
      box.replaceChildren();
      if (res.form_notice) box.append(node('p', res.form_notice, 'notice'));
      box.append(node('p', `Preview ID: ${getPreviewId(res) ?? 'н/д'} · ревизия ${getPreviewRevision(res, routeCurrent.revision)}`));
      if (res.affected !== undefined) box.append(node('p', 'Затронуто: ' + JSON.stringify(redactSecrets(res.affected))));
      if (res.diff !== undefined) jsonPre(box.appendChild(document.createElement('div')), res.diff);
      el('route-publish-confirm').checked = false;
      el('route-publish-btn').disabled = true;
      el('route-preview-panel').hidden = false;
      setStatus('routes-status', 'Предпросмотр маршрута готов. Подтвердите публикацию.');
    } catch (error) {
      if (seq === routesSeq && host.isAuthenticated()) {
        invalidateRoutePreview();
        setStatus('routes-status', formatError(error), true);
      }
    }
  });

  el('route-publish-confirm').onchange = () => {
    el('route-publish-btn').disabled = !el('route-publish-confirm').checked || !routePreview || routeCurrent?.dirty;
  };

  el('route-publish-btn').onclick = () => void runMutation(async () => {
    if (!routeCurrent || !routePreview || !el('route-publish-confirm').checked || routeCurrent.dirty) return;
    const reason = el('route-reason').value.trim();
    if (!reason) {
      setStatus('routes-status', 'Укажите причину публикации маршрута.', true);
      el('route-reason').focus();
      return;
    }
    const seq = routesSeq;
    const cat = routeCurrent.category;
    setStatus('routes-status', 'Публикация маршрута…');
    try {
      const body = {
        preview_id: getPreviewId(routePreview),
        fingerprint: getPreviewFingerprint(routePreview),
        expected_revision: getPreviewRevision(routePreview, routeCurrent.revision),
        reason,
      };
      routeOp = opKey(routeOp, body);
      await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(cat) + '/publish', {
        method: 'POST',
        headers: { 'Idempotency-Key': routeOp.key },
        body: routeOp.payload,
      });
      if (seq !== routesSeq || !host.isAuthenticated()) return;
      await openRoute(cat);
      await loadRoutes(false);
      setStatus('routes-status', `Маршрут ${categoryLabel(cat)} опубликован.`);
    } catch (error) {
      if (seq === routesSeq && host.isAuthenticated()) {
        invalidateRoutePreview();
        setStatus('routes-status', formatError(error), true);
      }
    }
  });

  el('route-discard-btn').onclick = () => void runMutation(async () => {
    if (!routeCurrent) return;
    const seq = routesSeq;
    const cat = routeCurrent.category;
    const reason = el('route-reason').value.trim() || 'Сброс черновика маршрута администратором';
    setStatus('routes-status', 'Сброс черновика маршрута…');
    try {
      await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(cat) + '/draft', {
        method: 'DELETE',
        body: JSON.stringify({ expected_revision: routeCurrent.revision, reason }),
      });
      if (seq !== routesSeq || !host.isAuthenticated()) return;
      await openRoute(cat);
      await loadRoutes(false);
      setStatus('routes-status', 'Черновик маршрута сброшен.');
    } catch (error) {
      if (seq === routesSeq && host.isAuthenticated()) setStatus('routes-status', formatError(error), true);
    }
  });

  el('route-cancel-btn').onclick = () => {
    resetRouteEditor();
    setStatus('routes-status', 'Редактирование закрыто. Выберите маршрут из списка.');
  };

  el('route-rollback-confirm-check').onchange = () => {
    el('route-rollback-confirm-btn').disabled = !el('route-rollback-confirm-check').checked || !routeRollbackTarget;
  };
  el('route-rollback-cancel-btn').onclick = () => {
    routeRollbackTarget = null;
    el('route-rollback-panel').hidden = true;
    el('route-rollback-confirm-check').checked = false;
    el('route-rollback-confirm-btn').disabled = true;
  };
  el('route-rollback-confirm-btn').onclick = () => void runMutation(async () => {
    if (!routeCurrent || !routeRollbackTarget || !el('route-rollback-confirm-check').checked) return;
    const reason = el('route-rollback-reason').value.trim();
    if (!reason) {
      setStatus('routes-status', 'Укажите причину отката маршрута.', true);
      el('route-rollback-reason').focus();
      return;
    }
    const seq = routesSeq;
    const cat = routeCurrent.category;
    const sourceVersion = routeRollbackTarget.id ?? routeRollbackTarget.version_id ?? String(routeRollbackTarget.revision);
    setStatus('routes-status', 'Выполнение отката маршрута…');
    try {
      const body = { source_version: sourceVersion, expected_revision: routeCurrent.revision, reason };
      routeRollbackOp = opKey(routeRollbackOp, body);
      await host.adminRequest('/api/v1/admin/routes/' + encodeURIComponent(cat) + '/rollback', {
        method: 'POST',
        headers: { 'Idempotency-Key': routeRollbackOp.key },
        body: routeRollbackOp.payload,
      });
      if (seq !== routesSeq || !host.isAuthenticated()) return;
      await openRoute(cat);
      await loadRoutes(false);
      setStatus('routes-status', `Выполнен откат маршрута к версии ${sourceVersion}.`);
    } catch (error) {
      if (seq === routesSeq && host.isAuthenticated()) setStatus('routes-status', formatError(error), true);
    }
  });
  el('route-history-more').onclick = () => {
    if (routeCurrent) void loadRouteHistory(routeCurrent.category, true).catch(err => setStatus('routes-status', formatError(err), true));
  };

  window.__r114Routing = {
    load(target) {
      if (target === 'studios') {
        studiosCursor = null;
        resetStudioTogglePanel();
        void loadStudios(false);
      } else if (target === 'models') {
        modelsCursor = null;
        resetModelCard();
        void loadModels(false);
      } else if (target === 'routes') {
        routesCursor = null;
        resetRouteEditor();
        void loadRoutes(false);
      }
    },
    reset() {
      studiosSeq++;
      modelsSeq++;
      routesSeq++;
      studiosCursor = null;
      modelsCursor = null;
      routesCursor = null;
      resetStudioTogglePanel();
      resetModelCard();
      resetRouteEditor();
      for (const id of ['studios-list', 'models-list', 'routes-list']) {
        el(id)?.replaceChildren();
      }
      for (const id of ['studios-status', 'models-status', 'routes-status']) {
        if (el(id)) el(id).textContent = '';
      }
      for (const id of ['studios-more', 'models-more', 'routes-more']) {
        if (el(id)) el(id).hidden = true;
      }
    },
  };
})();
