/* R1-17: User Mini App Studios (U04-U19).
 * Single dynamic capability-schema renderer, owned multipart uploads, draft/quote invalidation,
 * canonical job status, and 4-category works library with safe repeat-to-draft.
 * Zero client-side price math and zero credential persistence.
 */
'use strict';
(() => {
  const STUDIOS = [
    { category: 'image', label: 'Фото', legacyOps: ['images.generate'] },
    { category: 'video', label: 'Видео', legacyOps: ['video'] },
    { category: 'audio', label: 'Озвучка текста', legacyOps: ['audio.speech'] },
    { category: 'music', label: 'Музыка', legacyOps: ['audio.generate'] },
  ];

  const OP_TO_CATEGORY = {
    'images.generate': 'image',
    video: 'video',
    'audio.speech': 'audio',
    'audio.generate': 'music',
  };

  const JOB_STATE_LABELS = {
    queued: 'В очереди',
    pending: 'Ожидает запуска',
    dispatching: 'Выполняется',
    uncertain: 'Результат уточняется',
    succeeded: 'Готово',
    completed: 'Готово',
    failed: 'Ошибка выполнения',
    cancelled: 'Отменено',
  };

  const ACCOUNT_DENIED_CODES = new Set([
    'AUTH_REQUIRED',
    'SESSION_EXPIRED',
    'ADMISSION_DENIED',
    'ADMISSION_REVOKED',
    'CONSENT_REQUIRED',
  ]);

  let cfg = {
    request: null,
    getToken: null,
    onAuthFailure: null,
    navigate: null,
  };

  let stateSeq = 0;
  let activeCategory = null;
  let activeModels = [];
  let activeModel = null;
  let activeCapability = null;
  let activeSchemaFields = [];
  let draftParams = {};
  let draftUploads = {}; // fieldName -> [{ upload_id, media_ref, filename, mime_type, byte_size }]
  let activeQuote = null;
  let quotePending = false;
  let confirmPending = false;
  let confirmOp = null;
  let quoteOp = null;
  let activeJobId = null;
  let activeJob = null;
  let libraryKind = 'image';
  let libraryCursor = null;
  let libraryCursorHistory = [];
  let libraryWork = null;
  const mediaBlobUrls = new Set();

  function node(tag, text, className) {
    const el = document.createElement(tag);
    if (text !== undefined && text !== null) el.textContent = String(text);
    if (className) el.className = className;
    return el;
  }

  function clearBlobUrls() {
    for (const url of mediaBlobUrls) URL.revokeObjectURL(url);
    mediaBlobUrls.clear();
  }

  function currentToken() {
    if (typeof cfg.getToken === 'function') return cfg.getToken();
    return window.__r122UserHost?.getToken?.() ?? null;
  }

  function isAuthenticated() {
    if (cfg.getToken) return Boolean(cfg.getToken());
    if (window.__r122UserHost?.isAuthenticated) return window.__r122UserHost.isAuthenticated();
    return Boolean(currentToken());
  }

  function draftStorageKey(bindingId) {
    return bindingId ? 'r117.draft.' + String(bindingId) : null;
  }

  function saveDraftStorage(bindingId) {
    const key = draftStorageKey(bindingId);
    if (!key) return;
    try {
      // Store only non-secret user form draft values; never tokens, initData, or quotes.
      const safe = {
        binding_id: bindingId,
        category: activeCategory,
        params: draftParams,
        uploads: draftUploads,
      };
      sessionStorage.setItem(key, JSON.stringify(safe));
    } catch {
      // Ignore storage quota/privacy mode failures.
    }
  }

  function loadDraftStorage(bindingId) {
    const key = draftStorageKey(bindingId);
    if (!key) return null;
    try {
      const raw = sessionStorage.getItem(key);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== 'object' || parsed.binding_id !== bindingId) return null;
      return parsed;
    } catch {
      return null;
    }
  }

  function clearDraftStorage(bindingId) {
    const key = draftStorageKey(bindingId);
    if (!key) return;
    try {
      sessionStorage.removeItem(key);
    } catch {
      // Ignore.
    }
  }

  function clearAllDraftStorage() {
    try {
      const toRemove = [];
      for (let i = 0; i < sessionStorage.length; i++) {
        const k = sessionStorage.key(i);
        if (k && k.startsWith('r117.draft.')) toRemove.push(k);
      }
      for (const k of toRemove) sessionStorage.removeItem(k);
    } catch {
      // Ignore.
    }
  }

  function formatBytes(bytes) {
    const raw = String(bytes ?? '').trim();
    if (!/^\d+$/.test(raw)) return 'н/д';
    const n = Number(raw);
    if (n < 1024) return `${n} Б`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} КиБ`;
    return `${(n / (1024 * 1024)).toFixed(2)} МиБ`;
  }

  function formatHistoricalPrice(price) {
    if (!price || typeof price !== 'object') return 'Цена неизвестна';
    if (price.funding === 'free') return 'Бесплатно';
    if (price.funding === 'grant') return 'Грант';
    if (price.funding === 'mixed') {
      return price.amount ? `${price.amount} ${price.unit || ''} · Смешанная оплата`.trim() : 'Смешанная оплата';
    }
    if (price.amount !== null && price.amount !== undefined && price.amount !== '') {
      return `${price.amount} ${price.unit || 'darkflow_token'}`.trim();
    }
    return 'Цена неизвестна';
  }

  function ensureHost(id, parentSelector) {
    let hostEl = document.getElementById(id);
    if (hostEl) return hostEl;
    const parent = document.querySelector(parentSelector) || document.querySelector('main') || document.body;
    hostEl = document.createElement('div');
    hostEl.id = id;
    hostEl.hidden = true;
    parent.append(hostEl);
    return hostEl;
  }

  function handleAuthDenial(error) {
    reset();
    if (typeof cfg.onAuthFailure === 'function') {
      cfg.onAuthFailure(error);
    } else if (window.__r122UserHost?.clearAccess) {
      window.__r122UserHost.clearAccess(error);
    }
  }

  async function apiRequest(path, options = {}, { binary = false } = {}) {
    if (!isAuthenticated()) {
      const err = Object.assign(Error('Откройте приложение заново из Telegram.'), { status: 401, code: 'AUTH_REQUIRED' });
      handleAuthDenial(err);
      throw err;
    }

    const tok = currentToken();
    const isForm = typeof FormData !== 'undefined' && options.body instanceof FormData;
    const headers = {
      'X-Contract-Version': 'r1',
      'X-Request-ID': crypto.randomUUID(),
      ...(!isForm && options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers ?? {}),
      ...(tok ? { Authorization: 'Bearer ' + tok } : {}),
    };

    let response;
    if (typeof cfg.request === 'function' && !isForm && !binary) {
      try {
        response = await cfg.request(path, { ...options, headers });
      } catch (err) {
        if (err?.status === 401 || (err?.status === 403 && (!err?.code || ACCOUNT_DENIED_CODES.has(err.code)))) {
          handleAuthDenial(err);
        }
        throw err;
      }
    } else {
      try {
        response = await fetch(path, { ...options, headers });
      } catch (err) {
        if (!(err instanceof TypeError)) throw err;
        throw Object.assign(Error('Нет связи с сервером. Проверьте подключение и повторите попытку.'), { networkError: true });
      }
    }

    if (binary && response.ok) {
      const blob = await response.blob();
      const mime = (response.headers?.get('Content-Type') || blob.type || '').split(';')[0].trim().toLowerCase();
      return { blob, mime };
    }

    let body = null;
    const raw = typeof response.text === 'function' ? await response.text() : '';
    if (raw) {
      try { body = JSON.parse(raw); } catch { body = null; }
    } else if (typeof response.json === 'function') {
      try { body = await response.json(); } catch { body = null; }
    }

    const code = body?.error?.code ?? body?.code ?? (raw && /^[A-Z0-9_]+$/.test(raw.trim()) ? raw.trim() : undefined);
    if (response.status === 401 || (response.status === 403 && (!code || ACCOUNT_DENIED_CODES.has(code)))) {
      const err = Object.assign(
        Error(response.status === 401
          ? 'Сессия истекла. Откройте приложение заново из Telegram.'
          : 'Доступ ограничен. Откройте бот и проверьте доступ к аккаунту.'),
        { status: response.status, code: code || 'AUTH_REQUIRED' },
      );
      handleAuthDenial(err);
      throw err;
    }

    if (response.status === 428) {
      let docs = body?.data ?? body;
      if (!docs?.documents) {
        const res = await fetch('/api/v1/legal');
        if (res.ok) {
          const val = await res.json();
          docs = val.data ?? val;
        }
      }
      window.__r122UserHost?.offerConsent?.(docs);
      throw Object.assign(Error('Прочитайте документы и подтвердите согласие.'), { status: 428, code: 'CONSENT_REQUIRED' });
    }

    if (!response.ok) {
      const msg = body?.error?.message ?? body?.message ?? (
        code === 'QUOTE_EXPIRED' ? 'Срок действия расчёта истёк. Нажмите «Рассчитать стоимость» заново.'
        : code === 'CANCEL_NOT_ALLOWED' ? 'Отмена невозможна: задание уже передано в работу.'
        : code === 'INSUFFICIENT_FUNDS' ? 'Недостаточно средств для подтверждения задания.'
        : response.status === 404 ? 'Модель, задание или файл недоступны.'
        : response.status === 409 ? 'Состояние изменилось. Обновите данные и проверьте заново.'
        : response.status === 413 ? 'Размер файла превышает допустимый лимит.'
        : response.status === 415 ? 'Неподдерживаемый формат файла.'
        : response.status === 422 ? 'Проверьте корректность заполненных параметров.'
        : 'Не удалось выполнить запрос.'
      );
      throw Object.assign(Error(msg), { status: response.status, code });
    }

    return body?.data ?? body;
  }

  function studioLabel(category) {
    return STUDIOS.find(s => s.category === category)?.label ?? category;
  }

  function inferModelCategory(model) {
    if (model?.category) return model.category;
    return OP_TO_CATEGORY[model?.operation] ?? 'image';
  }

  function normalizeCapabilityFields(cap) {
    if (Array.isArray(cap?.fields) && cap.fields.length) {
      return cap.fields.map(f => ({
        name: f.name,
        type: f.type || 'string',
        title: f.label || f.title || f.name,
        description: f.description || '',
        required: Boolean(f.required),
        default: f.default,
        values: f.values || f.options || [],
        min_length: f.min_length,
        max_length: f.max_length,
        minimum: f.minimum,
        maximum: f.maximum,
        allowed_mime: f.allowed_mime || cap.allowed_mimes || [],
        max_size_bytes: f.max_size_bytes,
        min_count: f.min_count,
        max_count: f.max_count || cap.max_uploads || 1,
        required_file: Boolean(f.required_file || f.required),
        incompatible_with: f.incompatible_with || [],
      }));
    }

    const schema = cap?.input_schema ?? cap?.schema ?? {};
    const props = schema.properties ?? {};
    const requiredSet = new Set(Array.isArray(schema.required) ? schema.required : []);
    const out = [];
    for (const [name, spec] of Object.entries(props)) {
      if (!spec || typeof spec !== 'object') continue;
      out.push({
        name,
        type: spec.type || 'string',
        title: spec.label || spec.title || name,
        description: spec.description || '',
        required: requiredSet.has(name),
        default: spec.default,
        values: spec.values || spec.options || [],
        min_length: spec.min_length,
        max_length: spec.max_length,
        minimum: spec.minimum,
        maximum: spec.maximum,
        allowed_mime: spec.allowed_mime || cap?.allowed_mimes || [],
        max_size_bytes: spec.max_size_bytes,
        min_count: spec.min_count,
        max_count: spec.max_count || cap?.max_uploads || 1,
        required_file: Boolean(spec.required_file || requiredSet.has(name)),
        incompatible_with: spec.incompatible_with || [],
      });
    }
    if (!out.length) {
      out.push({
        name: 'prompt',
        type: 'string',
        title: 'Описание запроса',
        description: '',
        required: true,
        max_length: 3000,
      });
    }
    return out;
  }

  function invalidateQuote(statusText = '') {
    activeQuote = null;
    quoteOp = null;
    confirmOp = null;
    const quoteBox = document.getElementById('r117-quote-box');
    if (quoteBox) {
      quoteBox.replaceChildren();
      quoteBox.hidden = true;
    }
    const statusEl = document.getElementById('r117-form-status');
    if (statusEl && statusText !== undefined) {
      statusEl.textContent = statusText;
      statusEl.dataset.error = 'false';
    }
  }

  function setFormStatus(msg, isError = false) {
    const el = document.getElementById('r117-form-status');
    if (!el) return;
    el.textContent = msg;
    el.dataset.error = isError ? 'true' : 'false';
  }

  function setHubStatus(msg, isError = false) {
    const el = document.getElementById('r117-studio-status');
    if (!el) return;
    el.textContent = msg;
    el.dataset.error = isError ? 'true' : 'false';
  }

  function renderLoading(hostEl, text) {
    hostEl.hidden = false;
    hostEl.replaceChildren(node('p', text, 'notice'));
  }

  function renderErrorWithRetry(hostEl, errorMessage, retryFn, backFn) {
    hostEl.hidden = false;
    const wrap = node('article', undefined, 'card');
    const errP = node('p', errorMessage, 'notice');
    errP.dataset.error = 'true';
    wrap.append(errP);
    const actions = node('div', undefined, 'actions');
    if (retryFn) {
      const retryBtn = node('button', 'Повторить', 'primary');
      retryBtn.type = 'button';
      retryBtn.onclick = retryFn;
      actions.append(retryBtn);
    }
    if (backFn) {
      const backBtn = node('button', '← Назад');
      backBtn.type = 'button';
      backBtn.onclick = backFn;
      actions.append(backBtn);
    }
    wrap.append(actions);
    hostEl.replaceChildren(wrap);
  }

  /* ==================== STUDIOS HUB & CATEGORY LIST (U04-U09) ==================== */

  async function renderStudiosHub() {
    if (typeof cfg.navigate === 'function') cfg.navigate('studio');
    const hostEl = ensureHost('r117-studios-host', '#studio');
    renderLoading(hostEl, 'Загрузка студий…');
    const seq = ++stateSeq;

    try {
      const data = await apiRequest('/api/v1/catalogue');
      if (seq !== stateSeq || !isAuthenticated()) return;

      const models = Array.isArray(data?.models) ? data.models : [];
      const studiosMeta = new Map();
      if (Array.isArray(data?.studios)) {
        for (const s of data.studios) {
          if (s?.category) studiosMeta.set(s.category, s);
        }
      } else if (data?.categories && typeof data.categories === 'object') {
        for (const [cat, meta] of Object.entries(data.categories)) {
          studiosMeta.set(cat, { category: cat, ...(meta || {}) });
        }
      }

      hostEl.replaceChildren();
      hostEl.hidden = false;
      const heading = node('h2', 'Студии генерации');
      const statusP = node('p', 'Выберите студию. Стоимость рассчитывается сервером перед запуском.', 'notice');
      statusP.id = 'r117-studio-status';
      const grid = node('div', undefined, 'section-grid');
      grid.id = 'r117-studio-grid';

      for (const st of STUDIOS) {
        const meta = studiosMeta.get(st.category);
        const count = meta?.model_count ?? models.filter(m => inferModelCategory(m) === st.category).length;
        const enabled = meta ? meta.enabled !== false : true;
        const btn = node('button', undefined, 'section-card');
        btn.type = 'button';
        btn.dataset.r117Studio = st.category;
        const txt = document.createElement('span');
        txt.append(node('strong', st.label));
        const sub = !enabled
          ? (meta?.empty_reason || 'Студия временно отключена')
          : count > 0
            ? `Доступно моделей: ${count}`
            : (meta?.empty_reason || 'Модели пока не подключены');
        txt.append(node('small', sub));
        btn.append(txt, node('span', '›'));
        btn.onclick = () => void openStudio(st.category);
        grid.append(btn);
      }

      const libActions = node('div', undefined, 'actions');
      const libBtn = node('button', 'Библиотека моих работ →');
      libBtn.type = 'button';
      libBtn.id = 'r117-open-library';
      libBtn.onclick = () => void openLibrary();
      libActions.append(libBtn);

      hostEl.append(heading, statusP, grid, libActions);
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(hostEl, error.message, () => void renderStudiosHub());
      }
    }
  }

  async function openStudio(category, { prefillDraft = null } = {}) {
    if (typeof cfg.navigate === 'function') cfg.navigate('studio');
    const hostEl = ensureHost('r117-studios-host', '#studio');
    activeCategory = category;
    activeModel = null;
    activeCapability = null;
    invalidateQuote();
    renderLoading(hostEl, `Загрузка моделей студии «${studioLabel(category)}»…`);
    const seq = ++stateSeq;

    try {
      const data = await apiRequest('/api/v1/catalogue');
      if (seq !== stateSeq || !isAuthenticated()) return;

      const models = Array.isArray(data?.models) ? data.models : [];
      let studioMeta = null;
      if (Array.isArray(data?.studios)) {
        studioMeta = data.studios.find(s => s?.category === category) ?? null;
      } else if (data?.categories && typeof data.categories === 'object') {
        studioMeta = data.categories[category] ?? null;
      }

      const matching = models.filter(m => inferModelCategory(m) === category);
      activeModels = matching;
      const studioEnabled = studioMeta ? studioMeta.enabled !== false : true;

      hostEl.replaceChildren();
      hostEl.hidden = false;
      const topBar = node('div', undefined, 'actions');
      const backBtn = node('button', '← К студиям');
      backBtn.type = 'button';
      backBtn.onclick = () => void renderStudiosHub();
      topBar.append(backBtn);

      const title = node('h2', `Студия: ${studioLabel(category)}`);
      const statusP = node('p', '', 'notice');
      statusP.id = 'r117-studio-status';
      hostEl.append(topBar, title, statusP);

      if (!studioEnabled || !matching.length) {
        const msg = !studioEnabled
          ? (studioMeta?.empty_reason || 'Студия временно отключена. Ранее созданные работы доступны в библиотеке.')
          : (studioMeta?.empty_reason || 'В этой студии пока нет доступных моделей.');
        setHubStatus(msg, false);
        const retryBtn = node('button', 'Обновить список');
        retryBtn.type = 'button';
        retryBtn.onclick = () => void openStudio(category);
        hostEl.append(retryBtn);
        return;
      }

      setHubStatus('Выберите модель. Расчёт стоимости выполняет сервер после ввода параметров.');
      const list = node('ul', undefined, 'cards');
      list.id = 'r117-model-list';
      const titleCounts = new Map();
      for (const m of matching) {
        const t = m.display_name || m.title || m.id;
        titleCounts.set(t, (titleCounts.get(t) || 0) + 1);
      }

      for (const m of matching) {
        const li = document.createElement('li');
        const displayTitle = m.display_name || m.title || m.id;
        const bindingId = m.binding_id || m.id;
        li.dataset.bindingId = bindingId;
        li.append(node('strong', displayTitle));
        if ((titleCounts.get(displayTitle) || 0) > 1 || m.binding_id) {
          li.append(node('small', `ID привязки: ${bindingId}`));
        }
        if (m.description) li.append(node('small', m.description));
        const chooseBtn = node('button', 'Выбрать модель', 'primary');
        chooseBtn.type = 'button';
        chooseBtn.onclick = () => void openModelCapabilityForm(m);
        li.append(chooseBtn);
        list.append(li);
      }
      hostEl.append(list);

      if (prefillDraft) {
        const target = matching.find(m =>
          (prefillDraft.binding_id && m.binding_id === prefillDraft.binding_id) ||
          (prefillDraft.model_id && m.id === prefillDraft.model_id)
        ) || matching[0];
        if (target) {
          await openModelCapabilityForm(target, { prefillDraft });
        }
      }
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(hostEl, error.message, () => void openStudio(category), () => void renderStudiosHub());
      }
    }
  }

  /* ==================== DYNAMIC CAPABILITY FORM & UPLOADS (U10-U12) ==================== */

  async function openModelCapabilityForm(model, { prefillDraft = null } = {}) {
    const hostEl = ensureHost('r117-studios-host', '#studio');
    const bindingKey = model.binding_id || model.id;
    activeModel = model;
    invalidateQuote();
    renderLoading(hostEl, `Загрузка параметров модели «${model.display_name || model.title || bindingKey}»…`);
    const seq = ++stateSeq;

    try {
      const qs = !model.binding_id && model.operation
        ? '?' + new URLSearchParams({ operation: model.operation, category: activeCategory || '' }).toString()
        : '';
      const cap = await apiRequest('/api/v1/models/' + encodeURIComponent(bindingKey) + '/capabilities' + qs);
      if (seq !== stateSeq || !isAuthenticated()) return;

      if (cap?.studio_enabled === false || cap?.model_enabled === false) {
        renderErrorWithRetry(
          hostEl,
          'Выбранная модель или студия сейчас отключена.',
          () => void openStudio(activeCategory),
          () => void renderStudiosHub(),
        );
        return;
      }

      activeCapability = cap;
      activeSchemaFields = normalizeCapabilityFields(cap);

      // Restore either explicit repeat-draft or safe non-secret sessionStorage draft (never auto-confirm).
      const stored = prefillDraft ? null : loadDraftStorage(bindingKey);
      const sourceInputs = prefillDraft?.inputs ?? stored?.params ?? {};
      const nextParams = {};
      const nextUploads = {};

      for (const field of activeSchemaFields) {
        if (['file', 'files', 'upload'].includes(field.type)) {
          const prefillFiles = Array.isArray(sourceInputs[field.name]) ? sourceInputs[field.name] : null;
          if (prefillDraft && prefillFiles) {
            nextUploads[field.name] = prefillFiles.map(item => typeof item === 'string'
              ? { upload_id: item, media_ref: item, filename: item, mime_type: 'файл', byte_size: '' }
              : { upload_id: item.upload_id || item.id, media_ref: item.media_ref || item.ref || item.upload_id || item.id, filename: item.filename || item.id || 'файл', mime_type: item.mime_type || 'файл', byte_size: item.byte_size ?? '' });
          } else {
            const prevUploads = stored?.uploads?.[field.name];
            nextUploads[field.name] = Array.isArray(prevUploads) ? prevUploads : [];
          }
        } else if (Object.hasOwn(sourceInputs, field.name)) {
          nextParams[field.name] = sourceInputs[field.name];
        } else if (field.default !== undefined) {
          nextParams[field.name] = field.default;
        } else if (field.type === 'boolean') {
          nextParams[field.name] = false;
        } else if (field.type === 'enum' && field.values?.length) {
          nextParams[field.name] = field.values[0];
        } else {
          nextParams[field.name] = '';
        }
      }
      draftParams = nextParams;
      draftUploads = nextUploads;

      renderCapabilityEditor(hostEl, prefillDraft);
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(
          hostEl,
          error.message,
          () => void openModelCapabilityForm(model, { prefillDraft }),
          () => void openStudio(activeCategory),
        );
      }
    }
  }

  function renderCapabilityEditor(hostEl, prefillDraft = null) {
    const model = activeModel;
    const bindingKey = model.binding_id || model.id;
    const displayTitle = model.display_name || model.title || bindingKey;

    hostEl.replaceChildren();
    hostEl.hidden = false;

    const navRow = node('div', undefined, 'actions');
    const backModelsBtn = node('button', '← К моделям');
    backModelsBtn.type = 'button';
    backModelsBtn.onclick = () => void openStudio(activeCategory);
    navRow.append(backModelsBtn);

    const card = node('section', undefined, 'card');
    card.id = 'r117-capability-card';
    card.append(node('h2', displayTitle));
    card.append(node('p', `Студия: ${studioLabel(activeCategory)} · binding_id: ${bindingKey}`, 'muted'));
    card.append(node('p', 'Стоимость рассчитывается сервером после нажатия «Рассчитать стоимость».', 'notice'));

    if (prefillDraft?.warnings?.length) {
      const warnBox = node('div', undefined, 'r114-preview-box');
      for (const w of prefillDraft.warnings) warnBox.append(node('p', w));
      card.append(warnBox);
    }

    const form = document.createElement('form');
    form.id = 'r117-capability-form';

    for (const field of activeSchemaFields) {
      const wrap = node('div', undefined, 'form-field');
      wrap.dataset.fieldName = field.name;

      if (['file', 'files', 'upload'].includes(field.type)) {
        renderUploadField(wrap, field, bindingKey);
        form.append(wrap);
        continue;
      }

      const label = node('label', `${field.title}${field.required ? ' *' : ''}`);
      const inputId = 'r117-field-' + field.name;
      label.htmlFor = inputId;

      let control;
      if (field.type === 'enum' || field.type === 'select') {
        control = document.createElement('select');
        const vals = field.values ?? [];
        for (let idx = 0; idx < vals.length; idx++) {
          const val = vals[idx];
          const opt = document.createElement('option');
          opt.value = String(idx);
          opt.textContent = String(val);
          control.append(opt);
        }
        const curIdx = vals.findIndex(v => v === draftParams[field.name] || String(v) === String(draftParams[field.name]));
        control.value = curIdx >= 0 ? String(curIdx) : (vals.length ? '0' : '');
      } else if (field.type === 'boolean') {
        control = document.createElement('input');
        control.type = 'checkbox';
        control.checked = Boolean(draftParams[field.name]);
        label.replaceChildren(control, document.createTextNode(` ${field.title}`));
      } else if (field.type === 'integer' || field.type === 'number') {
        control = document.createElement('input');
        control.type = 'number';
        control.step = field.type === 'integer' ? '1' : 'any';
        if (field.minimum !== undefined && field.minimum !== null) control.min = String(field.minimum);
        if (field.maximum !== undefined && field.maximum !== null) control.max = String(field.maximum);
        control.value = draftParams[field.name] !== undefined && draftParams[field.name] !== null ? String(draftParams[field.name]) : '';
      } else if (field.type === 'textarea' || field.name === 'prompt' || (field.max_length && field.max_length > 160)) {
        control = document.createElement('textarea');
        control.rows = 4;
        if (field.min_length !== undefined) control.minLength = field.min_length;
        if (field.max_length !== undefined) control.maxLength = field.max_length;
        control.value = String(draftParams[field.name] ?? '');
      } else {
        control = document.createElement('input');
        control.type = 'text';
        if (field.min_length !== undefined) control.minLength = field.min_length;
        if (field.max_length !== undefined) control.maxLength = field.max_length;
        control.value = String(draftParams[field.name] ?? '');
      }

      control.id = inputId;
      control.name = field.name;
      if (field.required && field.type !== 'boolean') control.required = true;

      const onChanged = () => {
        if (field.type === 'enum' || field.type === 'select') {
          const vals = field.values ?? [];
          const pickedIdx = parseInt(control.value, 10);
          draftParams[field.name] = Number.isInteger(pickedIdx) && pickedIdx >= 0 && pickedIdx < vals.length ? vals[pickedIdx] : control.value;
        } else if (field.type === 'boolean') {
          draftParams[field.name] = control.checked;
        } else if (field.type === 'integer' && /^-?\d+$/.test(control.value.trim())) {
          draftParams[field.name] = parseInt(control.value.trim(), 10);
        } else if (field.type === 'number' && control.value.trim() !== '' && Number.isFinite(Number(control.value.trim()))) {
          draftParams[field.name] = Number(control.value.trim());
        } else {
          draftParams[field.name] = control.value;
        }
        saveDraftStorage(bindingKey);
        invalidateQuote('Параметры изменены. Нажмите «Рассчитать стоимость» заново.');
      };
      control.addEventListener(field.type === 'boolean' || control.tagName === 'SELECT' ? 'change' : 'input', onChanged);

      if (field.type === 'boolean') {
        wrap.append(label);
      } else {
        wrap.append(label, control);
      }
      if (field.description) wrap.append(node('small', field.description, 'muted'));
      if (field.incompatible_with?.length) {
        wrap.append(node('small', `Несовместимо с: ${field.incompatible_with.join(', ')}`, 'muted'));
      }
      form.append(wrap);
    }

    const statusP = node('p', '', 'notice');
    statusP.id = 'r117-form-status';
    statusP.setAttribute('role', 'status');
    statusP.setAttribute('aria-live', 'polite');

    const actions = node('div', undefined, 'actions');
    const quoteBtn = node('button', 'Рассчитать стоимость', 'primary');
    quoteBtn.id = 'r117-quote-btn';
    quoteBtn.type = 'submit';
    const resetDraftBtn = node('button', 'Очистить черновик');
    resetDraftBtn.type = 'button';
    resetDraftBtn.onclick = () => {
      clearDraftStorage(bindingKey);
      draftParams = {};
      draftUploads = {};
      invalidateQuote();
      void openModelCapabilityForm(model);
    };
    actions.append(quoteBtn, resetDraftBtn);

    const quoteBox = node('div', undefined, 'r114-preview-box');
    quoteBox.id = 'r117-quote-box';
    quoteBox.hidden = true;

    form.onsubmit = event => {
      event.preventDefault();
      void requestQuote();
    };

    form.append(statusP, actions);
    card.append(form, quoteBox);
    hostEl.append(navRow, card);
  }

  function renderUploadField(wrap, field, bindingKey) {
    const maxCount = field.max_count || 1;
    const label = node('label', `${field.title}${field.required_file ? ' *' : ''} (до ${maxCount})`);
    const input = document.createElement('input');
    input.id = 'r117-upload-' + field.name;
    input.type = 'file';
    if (field.allowed_mime?.length) input.accept = field.allowed_mime.join(',');
    const uploadStatus = node('p', '', 'muted');
    uploadStatus.id = 'r117-upload-status-' + field.name;
    const listBox = node('div', undefined, 'r114-list');
    listBox.id = 'r117-upload-list-' + field.name;

    function refreshList() {
      listBox.replaceChildren();
      const items = draftUploads[field.name] ?? [];
      for (let i = 0; i < items.length; i++) {
        const up = items[i];
        const row = node('div', undefined, 'r114-binding-row');
        const info = node('div', undefined, 'r114-binding-info');
        info.append(node('strong', up.filename || up.upload_id));
        info.append(node('small', `${up.mime_type || 'файл'} · ${formatBytes(up.byte_size)} · ${up.media_ref || up.upload_id}`));
        const btns = node('div', undefined, 'actions');
        const replaceBtn = node('button', 'Заменить');
        replaceBtn.type = 'button';
        replaceBtn.onclick = () => {
          input.dataset.replaceIndex = String(i);
          input.click();
        };
        const removeBtn = node('button', 'Удалить');
        removeBtn.type = 'button';
        removeBtn.onclick = () => {
          items.splice(i, 1);
          saveDraftStorage(bindingKey);
          invalidateQuote('Вложение удалено. Рассчитайте стоимость заново.');
          refreshList();
        };
        btns.append(replaceBtn, removeBtn);
        row.append(info, btns);
        listBox.append(row);
      }
    }

    input.onchange = async () => {
      const file = input.files?.[0];
      if (!file) return;
      const replaceIdx = input.dataset.replaceIndex !== undefined && input.dataset.replaceIndex !== ''
        ? parseInt(input.dataset.replaceIndex, 10)
        : null;
      delete input.dataset.replaceIndex;

      const items = draftUploads[field.name] ?? (draftUploads[field.name] = []);
      if (replaceIdx === null && items.length >= maxCount) {
        uploadStatus.textContent = `Максимум файлов: ${maxCount}. Удалите или замените существующий файл.`;
        input.value = '';
        return;
      }

      uploadStatus.textContent = `Загрузка «${file.name}»…`;
      input.disabled = true;
      try {
        const fd = new FormData();
        fd.append('purpose', 'generation');
        fd.append('file', file, file.name);
        const uploaded = await apiRequest('/api/v1/uploads', { method: 'POST', body: fd });
        if (!isAuthenticated()) return;
        const record = {
          upload_id: uploaded.upload_id || uploaded.id,
          media_ref: uploaded.media_ref || ('owned_upload:' + (uploaded.upload_id || uploaded.id)),
          filename: uploaded.filename || file.name,
          mime_type: uploaded.mime_type || file.type || 'application/octet-stream',
          byte_size: uploaded.byte_size ?? file.size,
        };
        if (replaceIdx !== null && replaceIdx >= 0 && replaceIdx < items.length) {
          items[replaceIdx] = record;
        } else {
          items.push(record);
        }
        saveDraftStorage(bindingKey);
        invalidateQuote('Файл загружен. Нажмите «Рассчитать стоимость».');
        uploadStatus.textContent = `Загружено: ${record.filename} (${record.mime_type}, ${formatBytes(record.byte_size)})`;
        refreshList();
      } catch (error) {
        if (isAuthenticated()) uploadStatus.textContent = error.message;
      } finally {
        input.disabled = false;
        input.value = '';
      }
    };

    refreshList();
    wrap.append(label, input, uploadStatus, listBox);
  }

  function collectUploadIds() {
    const ids = [];
    for (const arr of Object.values(draftUploads)) {
      for (const item of arr ?? []) {
        if (item?.upload_id) ids.push(item.upload_id);
      }
    }
    return ids;
  }

  async function requestQuote() {
    if (quotePending || confirmPending || !activeModel || !isAuthenticated()) return;
    const bindingKey = activeModel.binding_id || activeModel.id;
    const uploadIds = collectUploadIds();
    const paramsPayload = {};
    for (const field of activeSchemaFields) {
      if (['file', 'files', 'upload'].includes(field.type)) {
        const list = draftUploads[field.name] ?? [];
        if (list.length) {
          paramsPayload[field.name] = list.map(x => x.media_ref || x.upload_id);
        }
      } else {
        const val = draftParams[field.name];
        if (!field.required && (val === '' || val === undefined || val === null)) continue;
        paramsPayload[field.name] = val;
      }
    }

    const bodyObj = {
      ...(activeModel.binding_id ? { binding_id: activeModel.binding_id } : { model: activeModel.id }),
      ...(activeModel.id ? { model: activeModel.id } : {}),
      ...(paramsPayload.prompt !== undefined ? { prompt: paramsPayload.prompt } : {}),
      ...(paramsPayload.voice !== undefined ? { voice: paramsPayload.voice } : {}),
      params: paramsPayload,
      upload_ids: uploadIds,
    };
    const serialized = JSON.stringify(bodyObj);
    if (!quoteOp || quoteOp.payload !== serialized) {
      quoteOp = { payload: serialized, key: crypto.randomUUID() };
    }

    quotePending = true;
    const quoteBtn = document.getElementById('r117-quote-btn');
    if (quoteBtn) quoteBtn.disabled = true;
    setFormStatus('Сервер рассчитывает стоимость…');

    try {
      const res = await apiRequest('/api/v1/quotes', {
        method: 'POST',
        headers: { 'Idempotency-Key': quoteOp.key },
        body: serialized,
      });
      if (!isAuthenticated()) return;
      activeQuote = res;
      renderQuoteConfirmation(res, paramsPayload);
      setFormStatus('Стоимость рассчитана сервером. Средства ещё не списаны.');
    } catch (error) {
      if (isAuthenticated()) setFormStatus(error.message, true);
    } finally {
      quotePending = false;
      if (quoteBtn && isAuthenticated()) quoteBtn.disabled = false;
    }
  }

  function renderQuoteConfirmation(quote, paramsPayload) {
    const box = document.getElementById('r117-quote-box');
    if (!box) return;
    box.replaceChildren();
    box.hidden = false;

    const total = quote.total_cost ?? quote.price?.total ?? quote.retail_units ?? 'н/д';
    const unit = quote.unit ?? quote.price?.unit ?? 'darkflow_token';
    const modelTitle = quote.model_title ?? activeModel?.display_name ?? activeModel?.title ?? '';

    box.append(node('h3', 'Подтверждение запуска (U12)'));
    box.append(node('p', `Модель: ${modelTitle}`));
    box.append(node('p', `Итоговая стоимость: ${total} ${unit}`));
    if (quote.expires_at) box.append(node('p', `Расчёт действителен до: ${quote.expires_at}`, 'muted'));
    box.append(node('p', `Параметры: ${JSON.stringify(paramsPayload)}`, 'muted'));

    const actions = node('div', undefined, 'actions');
    const confirmBtn = node('button', `Подтвердить за ${total} ${unit}`, 'primary');
    confirmBtn.id = 'r117-confirm-job-btn';
    confirmBtn.type = 'button';
    confirmBtn.onclick = () => void confirmJob();

    const cancelBtn = node('button', 'Отменить расчёт');
    cancelBtn.id = 'r117-cancel-quote-btn';
    cancelBtn.type = 'button';
    cancelBtn.onclick = () => void cancelQuote();

    actions.append(confirmBtn, cancelBtn);
    box.append(actions);
  }

  async function cancelQuote() {
    if (!activeQuote?.quote_id && !activeQuote?.id) {
      invalidateQuote('Расчёт отменён.');
      return;
    }
    const qid = activeQuote.quote_id ?? activeQuote.id;
    try {
      await apiRequest('/api/v1/quotes/' + encodeURIComponent(qid) + '/cancel', { method: 'POST' });
      if (!isAuthenticated()) return;
      invalidateQuote('Расчёт отменён. Средства не списаны.');
    } catch (error) {
      if (isAuthenticated()) setFormStatus(error.message, true);
    }
  }

  async function confirmJob() {
    if (confirmPending || !activeQuote || !isAuthenticated()) return;
    const qid = activeQuote.quote_id ?? activeQuote.id;
    const payload = JSON.stringify({ quote_id: qid });
    if (!confirmOp || confirmOp.payload !== payload) {
      confirmOp = { payload, key: crypto.randomUUID() };
    }

    confirmPending = true;
    const btn = document.getElementById('r117-confirm-job-btn');
    if (btn) btn.disabled = true;
    setFormStatus('Подтверждение задания…');

    try {
      const job = await apiRequest('/api/v1/jobs', {
        method: 'POST',
        headers: { 'Idempotency-Key': confirmOp.key },
        body: payload,
      });
      if (!isAuthenticated()) return;
      const bindingKey = activeModel?.binding_id || activeModel?.id;
      clearDraftStorage(bindingKey);
      invalidateQuote('Задание принято в обработку.');
      await openJob(job.id || job.job_id);
    } catch (error) {
      if (isAuthenticated()) {
        if (error.code === 'QUOTE_EXPIRED' || error.status === 409) {
          invalidateQuote(error.message);
        }
        setFormStatus(error.message, true);
      }
    } finally {
      confirmPending = false;
      if (btn && isAuthenticated()) btn.disabled = false;
    }
  }

  /* ==================== JOB STATUS (U13) ==================== */

  async function openJob(jobId) {
    if (!jobId) return;
    if (typeof cfg.navigate === 'function') cfg.navigate('library');
    activeJobId = jobId;
    const hostEl = ensureHost('r117-job-host', '#library');
    renderLoading(hostEl, 'Загрузка статуса задания…');
    const seq = ++stateSeq;

    try {
      const job = await apiRequest('/api/v1/jobs/' + encodeURIComponent(jobId));
      if (seq !== stateSeq || !isAuthenticated()) return;
      activeJob = job;
      renderJobCard(hostEl, job);
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(hostEl, error.message, () => void openJob(jobId));
      }
    }
  }

  function renderJobCard(hostEl, job) {
    hostEl.replaceChildren();
    hostEl.hidden = false;

    const card = node('article', undefined, 'card');
    card.id = 'r117-job-card';
    const state = job.state || 'queued';
    card.append(node('h2', `Задание ${job.id}`));
    card.append(node('p', `Статус: ${JOB_STATE_LABELS[state] ?? state} (${state})`));
    if (job.demo || job.provider === 'demo') {
      card.append(node(
        'p',
        'DEMO-режим: синтетический тестовый результат (не ответ реального AI-провайдера).',
        'notice',
      ));
    }

    if (state === 'uncertain' || job.reconciliation_required) {
      card.append(node(
        'p',
        'Результат операции пока неизвестен. Идёт сверка — не запускайте повторно, чтобы избежать дублирующего списания.',
        'notice',
      ));
    }

    if (job.quoted_cost !== undefined && job.quoted_cost !== null) {
      card.append(node('p', `Котировка: ${job.quoted_cost} darkflow_token · Списано: ${job.charged_cost ?? '0'} · Возвращено: ${job.refunded_cost ?? '0'}`, 'muted'));
    }

    const statusP = node('p', '', 'notice');
    statusP.id = 'r117-job-action-status';

    const actions = node('div', undefined, 'actions');
    const refreshBtn = node('button', 'Обновить статус', 'primary');
    refreshBtn.id = 'r117-job-refresh';
    refreshBtn.type = 'button';
    refreshBtn.onclick = () => void openJob(job.id);
    actions.append(refreshBtn);

    if (job.can_cancel === true) {
      const cancelBtn = node('button', 'Отменить задание');
      cancelBtn.id = 'r117-job-cancel';
      cancelBtn.type = 'button';
      cancelBtn.onclick = async () => {
        cancelBtn.disabled = true;
        statusP.textContent = 'Отмена задания…';
        try {
          await apiRequest('/api/v1/jobs/' + encodeURIComponent(job.id) + '/cancel', { method: 'POST' });
          if (isAuthenticated()) await openJob(job.id);
        } catch (err) {
          if (isAuthenticated()) statusP.textContent = err.message;
        } finally {
          cancelBtn.disabled = false;
        }
      };
      actions.append(cancelBtn);
    }

    if (state === 'succeeded' || state === 'completed' || job.result_url || job.work_id) {
      const libBtn = node('button', 'Открыть в библиотеке →');
      libBtn.id = 'r117-job-to-library';
      libBtn.type = 'button';
      libBtn.onclick = () => void openLibrary(job.category || activeCategory || 'image');
      actions.append(libBtn);
    }

    const backBtn = node('button', '← К студиям');
    backBtn.type = 'button';
    backBtn.onclick = () => void renderStudiosHub();
    actions.append(backBtn);

    card.append(statusP, actions);
    hostEl.append(card);
  }

  /* ==================== WORKS LIBRARY (U14-U19) ==================== */

  async function openLibrary(kind = libraryKind) {
    if (typeof cfg.navigate === 'function') cfg.navigate('work-library');
    libraryKind = kind || 'image';
    libraryCursor = null;
    libraryCursorHistory = [];
    await loadLibraryPage(null);
  }

  async function loadLibraryPage(cursor = null) {
    const hostEl = ensureHost('r117-library-host', '#work-library');
    renderLoading(hostEl, 'Загрузка библиотеки работ…');
    const seq = ++stateSeq;

    try {
      const qs = new URLSearchParams({ kind: libraryKind, limit: '5' });
      if (cursor) qs.set('cursor', cursor);
      const data = await apiRequest('/api/v1/works?' + qs);
      if (seq !== stateSeq || !isAuthenticated()) return;

      const items = data?.items ?? [];
      hostEl.replaceChildren();
      hostEl.hidden = false;

      const tabs = node('div', undefined, 'actions');
      tabs.id = 'r117-library-tabs';
      for (const st of STUDIOS) {
        const tBtn = node('button', st.label, st.category === libraryKind ? 'primary' : undefined);
        tBtn.type = 'button';
        tBtn.dataset.r117LibraryTab = st.category;
        tBtn.onclick = () => void openLibrary(st.category);
        tabs.append(tBtn);
      }
      hostEl.append(tabs);

      if (!items.length) {
        hostEl.append(node('p', 'В этом разделе пока нет сохранённых работ.', 'muted'));
      } else {
        const list = node('ul', undefined, 'cards');
        list.id = 'r117-library-list';
        for (const work of items) {
          const li = document.createElement('li');
          li.dataset.workId = work.id;
          const title = work.model?.title || work.model?.display_name || work.id;
          li.append(node('strong', title));
          li.append(node('p', work.excerpt || work.prompt || '(без описания)'));
          li.append(node('small', `${formatHistoricalPrice(work.price)} · ${work.created_at || ''}`));
          const openBtn = node('button', 'Открыть карточку');
          openBtn.type = 'button';
          openBtn.onclick = () => void openLibraryWork(work);
          li.append(openBtn);
          list.append(li);
        }
        hostEl.append(list);
      }

      const paging = node('div', undefined, 'paging');
      if (libraryCursorHistory.length) {
        const prevBtn = node('button', 'Предыдущая');
        prevBtn.type = 'button';
        prevBtn.onclick = () => {
          const prev = libraryCursorHistory.pop();
          libraryCursor = prev;
          void loadLibraryPage(prev);
        };
        paging.append(prevBtn);
      }
      if (data?.next_cursor) {
        const nextBtn = node('button', 'Следующая');
        nextBtn.type = 'button';
        nextBtn.onclick = () => {
          libraryCursorHistory.push(libraryCursor);
          libraryCursor = data.next_cursor;
          void loadLibraryPage(data.next_cursor);
        };
        paging.append(nextBtn);
      }
      if (paging.childNodes.length) hostEl.append(paging);
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(hostEl, error.message, () => void loadLibraryPage(cursor));
      }
    }
  }

  async function openLibraryWork(workSummary) {
    const hostEl = ensureHost('r117-library-host', '#work-library');
    renderLoading(hostEl, 'Загрузка карточки работы…');
    const seq = ++stateSeq;

    try {
      const work = await apiRequest(
        '/api/v1/works/' + encodeURIComponent(workSummary.kind || libraryKind) + '/' + encodeURIComponent(workSummary.id) + '/metadata',
      );
      if (seq !== stateSeq || !isAuthenticated()) return;
      libraryWork = work;

      hostEl.replaceChildren();
      hostEl.hidden = false;
      const card = node('article', undefined, 'card');
      card.id = 'r117-work-detail';
      card.append(node('h2', work.model?.title || work.id));
      if (work.demo || work.model?.provider === 'demo') {
        card.append(node(
          'p',
          'DEMO-режим: синтетический тестовый результат (не ответ реального AI-провайдера).',
          'notice',
        ));
      }
      card.append(node('p', `Историческая цена: ${formatHistoricalPrice(work.price)}`));
      card.append(node('p', work.prompt || '(без текста)'));
      if (work.inputs) card.append(node('p', `Параметры: ${JSON.stringify(work.inputs)}`, 'muted'));

      const mediaBox = node('div');
      const timelineBox = node('div');
      const statusP = node('p', '', 'notice');

      const actions = node('div', undefined, 'actions');
      const viewBtn = node('button', 'Открыть результат');
      viewBtn.type = 'button';
      viewBtn.onclick = async () => {
        statusP.textContent = 'Загрузка результата…';
        try {
          const { blob, mime } = await apiRequest(
            '/api/v1/works/' + encodeURIComponent(work.kind || libraryKind) + '/' + encodeURIComponent(work.id),
            {},
            { binary: true },
          );
          if (!isAuthenticated()) return;
          clearBlobUrls();
          const url = URL.createObjectURL(blob);
          mediaBlobUrls.add(url);
          let mediaEl;
          if (mime.startsWith('video/')) {
            mediaEl = document.createElement('video');
            mediaEl.controls = true;
            mediaEl.playsInline = true;
          } else if (mime.startsWith('audio/')) {
            mediaEl = document.createElement('audio');
            mediaEl.controls = true;
          } else {
            mediaEl = document.createElement('img');
            mediaEl.alt = 'Результат работы';
          }
          mediaEl.src = url;
          mediaBox.replaceChildren(mediaEl);
          statusP.textContent = '';
        } catch (err) {
          if (isAuthenticated()) statusP.textContent = err.message;
        }
      };

      const timelineBtn = node('button', 'Таймлайн');
      timelineBtn.type = 'button';
      timelineBtn.onclick = async () => {
        try {
          const tl = await apiRequest(
            '/api/v1/works/' + encodeURIComponent(work.kind || libraryKind) + '/' + encodeURIComponent(work.id) + '/timeline',
          );
          if (!isAuthenticated()) return;
          timelineBox.replaceChildren();
          const box = node('div', undefined, 'r114-preview-box');
          for (const ev of tl?.events ?? tl?.items ?? []) {
            box.append(node('p', `${ev.status || ev.event || ev.label} · ${ev.created_at || ev.at || ''}`));
          }
          timelineBox.append(box);
        } catch (err) {
          if (isAuthenticated()) statusP.textContent = err.message;
        }
      };

      const repeatBtn = node('button', 'Повторить', 'primary');
      repeatBtn.id = 'r117-work-repeat';
      repeatBtn.type = 'button';
      repeatBtn.onclick = async () => {
        statusP.textContent = 'Подготовка нового черновика…';
        try {
          const rep = await apiRequest(
            '/api/v1/works/' + encodeURIComponent(work.kind || libraryKind) + '/' + encodeURIComponent(work.id) + '/repeat',
            { method: 'POST' },
          );
          if (!isAuthenticated()) return;
          const draft = rep?.draft ?? rep;
          const targetCat = draft?.category || work.kind || libraryKind;
          await openStudio(targetCat, {
            prefillDraft: {
              binding_id: draft?.binding_id || work.model?.binding_id,
              model_id: work.model?.model_id,
              inputs: draft?.inputs ?? work.inputs ?? {},
              warnings: rep?.warnings ?? [],
            },
          });
        } catch (err) {
          if (isAuthenticated()) statusP.textContent = err.message;
        }
      };

      const backBtn = node('button', '← К списку');
      backBtn.type = 'button';
      backBtn.onclick = () => void loadLibraryPage(libraryCursor);

      actions.append(viewBtn, timelineBtn, repeatBtn, backBtn);
      card.append(statusP, mediaBox, timelineBox, actions);
      hostEl.append(card);
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(hostEl, error.message, () => void openLibraryWork(workSummary));
      }
    }
  }

  function reset() {
    stateSeq++;
    activeCategory = null;
    activeModels = [];
    activeModel = null;
    activeCapability = null;
    activeSchemaFields = [];
    draftParams = {};
    draftUploads = {};
    activeQuote = null;
    quotePending = false;
    confirmPending = false;
    confirmOp = null;
    quoteOp = null;
    activeJobId = null;
    activeJob = null;
    libraryWork = null;
    libraryCursor = null;
    libraryCursorHistory = [];
    clearAllDraftStorage();
    clearBlobUrls();
    for (const id of ['r117-studios-host', 'r117-job-host', 'r117-library-host']) {
      const hostEl = document.getElementById(id);
      if (hostEl) {
        hostEl.replaceChildren();
        hostEl.hidden = true;
      }
    }
  }

  function init(options = {}) {
    cfg = {
      request: options.request ?? null,
      getToken: options.getToken ?? null,
      onAuthFailure: options.onAuthFailure ?? null,
      navigate: options.navigate ?? null,
    };
  }

  window.R117StudiosUser = {
    init,
    openStudio,
    renderStudiosHub,
    openLibrary,
    openJob,
    reset,
  };
})();
