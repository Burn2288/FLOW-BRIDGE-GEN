/* R1-17: User Mini App Studios (U04-U19) — USER-UI-REDESIGN-01.
 * Single dynamic capability-schema renderer, owned multipart uploads, draft/quote invalidation,
 * canonical job status with safe auto-polling, 4-category works library, and unified media viewers.
 * Zero client-side price math, zero fake percentages, and zero credential persistence.
 */
'use strict';
(() => {
  const STUDIOS = [
    { category: 'image', label: 'Фото', art: 'photo3d', desc: 'Создавайте уникальные изображения', legacyOps: ['images.generate'] },
    { category: 'video', label: 'Видео', art: 'video3d', desc: 'Генерируйте ролики и анимацию', legacyOps: ['video'] },
    { category: 'audio', label: 'Озвучка', art: 'speech3d', desc: 'Создавайте голос и дикторскую речь', legacyOps: ['audio.speech'] },
    { category: 'music', label: 'Музыка', art: 'music3d', desc: 'Генерируйте треки в любом стиле', legacyOps: ['audio.generate'] },
  ];

  const SAMPLE_PROMPTS = {
    image: ['Киберпанк-закат над мегаполисом', 'Студийный портрет в неоновом свете', 'Минималистичная 3D-иконка кристалла'],
    video: ['Медленный пролёт камеры сквозь туманный лес', 'Оживший стеклянный логотип в неоновой студии'],
    audio: ['Привет! Добро пожаловать в Flow Bridge Gen.', 'Краткий анонс нового релиза спокойным голосом'],
    music: ['Энергичный синтвейв для ночной поездки, 120 BPM', 'Лёгкий лоу-фай бит для фокуса и работы'],
  };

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
    running: 'Выполняется',
    unknown: 'Результат уточняется',
    uncertain: 'Результат уточняется',
    succeeded: 'Готово',
    completed: 'Готово',
    failed: 'Ошибка выполнения',
    cancelled: 'Отменено',
  };

  const ACTIVE_JOB_STATES = new Set(['queued', 'pending', 'dispatching', 'running']);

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
    selectPanel: null,
    refreshWallet: null,
  };

  let stateSeq = 0;
  let studioScreen = 'hub'; // 'hub' | 'models' | 'editor'
  let libraryScreen = 'list'; // 'list' | 'detail'
  let activeCategory = null;
  let activeModels = [];
  let activeModel = null;
  let activeCapability = null;
  let activeSchemaFields = [];
  let draftParams = {};
  let draftUploads = {};
  let activeQuote = null;
  let quotePending = false;
  let confirmPending = false;
  let confirmOp = null;
  let quoteOp = null;
  let activeJobId = null;
  let activeJob = null;
  let jobPollTimer = null;
  let jobPollCount = 0;
  let libraryKind = 'all';
  let viewerReturn = null;
  let jobInStudio = false;
  let attachmentCleanup = null;
  let libraryCursor = null;
  let libraryCursorHistory = [];
  let librarySort = 'newest';
  let libraryScrollY = 0;
  let libraryWork = null;
  let sessionDialog = []; // discrete local session entries [{ role, text, jobId, state, createdAt }]
  const mediaBlobUrls = new Set();

  function node(tag, text, className) {
    const el = document.createElement(tag);
    if (text !== undefined && text !== null) el.textContent = String(text);
    if (className) el.className = className;
    return el;
  }

  function appendArt(container, name, size) {
    const art = window.FlowBridgeArt?.svg?.(name, size);
    if (art) container.append(art);
  }

  function clearJobPoll() {
    if (jobPollTimer !== null) {
      clearTimeout(jobPollTimer);
      jobPollTimer = null;
    }
  }

  function clearBlobUrls() {
    for (const media of document.querySelectorAll('#r117-studios-host audio, #r117-studios-host video, #r117-library-host audio, #r117-library-host video')) {
      media.pause(); media.removeAttribute('src'); media.load();
    }
    for (const url of mediaBlobUrls) URL.revokeObjectURL(url);
    mediaBlobUrls.clear();
  }

  function switchPanelOnly(panel) {
    if (typeof cfg.selectPanel === 'function') cfg.selectPanel(panel);
    else if (typeof cfg.navigate === 'function') cfg.navigate(panel);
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

  function formatDateBucket(iso) {
    if (!iso) return 'Без даты';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    const now = new Date();
    const localKey = value => [value.getFullYear(), value.getMonth(), value.getDate()].join('-');
    const todayKey = localKey(now);
    const yesterday = new Date(now); yesterday.setDate(yesterday.getDate() - 1);
    const yest = localKey(yesterday);
    const key = localKey(d);
    if (key === todayKey) return 'Сегодня';
    if (key === yest) return 'Вчера';
    return d.toLocaleDateString('ru-RU', { day: '2-digit', month: 'short', year: 'numeric' });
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

  function toggleLegacyStudioNav(show) {
    const legacy = document.getElementById('fb-studio-legacy-nav');
    if (legacy) legacy.hidden = !show;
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
      return { blob, mime, disposition: response.headers?.get('Content-Disposition') || '' };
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

  function studioSpec(category) {
    return STUDIOS.find(s => s.category === category) ?? STUDIOS[0];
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
    const box = node('div', undefined, 'fb-card');
    box.append(node('p', text, 'notice'), node('div', undefined, 'fb-shimmer-card'));
    hostEl.replaceChildren(box);
  }

  function renderErrorWithRetry(hostEl, errorMessage, retryFn, backFn) {
    hostEl.hidden = false;
    const wrap = node('article', undefined, 'card fb-card');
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

  /* ==================== STUDIOS HUB & CATEGORY LIST (Screen 02, U04-U09) ==================== */

  function studioTitle(kind) {
    return { image: 'Генерация изображения', video: 'Генерация видео', audio: 'Озвучка', music: 'Музыка' }[kind] || 'Библиотека';
  }

  function studioHint(kind) {
    return { image: 'Опишите, что вы хотите создать', video: 'Опишите, какое видео хотите создать', audio: 'Создайте озвучку для вашего проекта', music: 'Создайте уникальную музыку' }[kind];
  }

  function studioExample(kind) {
    return 'Например: «' + ({ image: 'Киберпанк-город на закате, неоновые огни, кинематографичный стиль', video: 'Киберпанк-город на закате, кинематографичный стиль, 10 секунд', audio: 'Дружелюбный дикторский голос, рекламный стиль, 30 секунд', music: 'Атмосферный эмбиент, спокойное настроение, 1 минута' }[kind] || '') + '»';
  }

  function studioPlaceholder(kind) {
    return { image: 'Введите подробный запрос для генерации изображения...', video: 'Введите подробный запрос для генерации видео...', audio: 'Введите текст для озвучки...', music: 'Опишите, какую музыку хотите создать...' }[kind];
  }

  async function fetchWorksPage(kind, cursor) {
    const kinds = kind === 'all' ? STUDIOS.map(st => st.category) : [kind];
    const cursors = kind === 'all' && cursor ? JSON.parse(cursor) : {};
    const pages = await Promise.all(kinds.map(async category => {
      if (cursors[category] === false) return { category, items: [], next_cursor: null };
      const qs = new URLSearchParams({ kind: category, limit: '5' });
      const current = kind === 'all' ? cursors[category] : cursor;
      if (current) qs.set('cursor', current);
      const page = await apiRequest('/api/v1/works?' + qs);
      return { ...page, category };
    }));
    const items = pages.flatMap(page => (page.items || []).map(work => ({ ...work, kind: page.category })));
    const next = Object.fromEntries(pages.map(page => [page.category, page.next_cursor || false]));
    return { items, next_cursor: kind === 'all' ? (Object.values(next).some(Boolean) ? JSON.stringify(next) : null) : pages[0]?.next_cursor };
  }

  function workCard(work, seq, onOpen) {
    const card = node('li', undefined, 'fb-library-card fb-media-card');
    card.dataset.r117WorkId = work.id;
    const button = node('button', undefined, 'fb-media-card-open'); button.type = 'button';
    const preview = node('div', undefined, 'fb-work-preview');
    const kind = work.kind || libraryKind;
    appendArt(preview, studioSpec(kind).art, 64);
    const previewButton = node('button', 'Предпросмотр', 'fb-pill-btn');
    previewButton.type = 'button';
    if (kind === 'image' || kind === 'video') {
      // No automatic original downloads: this explicit action uses the existing owned-media endpoint.
      previewButton.onclick = () => {
      previewButton.disabled = true;
      previewButton.textContent = 'Загрузка…';
      void apiRequest('/api/v1/works/' + encodeURIComponent(kind) + '/' + encodeURIComponent(work.id), {}, { binary: true }).then(({ blob, mime }) => {
        if (seq !== stateSeq || !preview.isConnected || !isAuthenticated()) return;
        if (!(mime.startsWith('image/') || mime.startsWith('video/'))) throw Error('Предпросмотр недоступен');
        const url = URL.createObjectURL(blob); mediaBlobUrls.add(url);
        const media = document.createElement(mime.startsWith('video/') ? 'video' : 'img');
        media.src = url;
        if (media.tagName === 'VIDEO') { media.muted = true; media.playsInline = true; media.preload = 'metadata'; }
        else media.alt = work.excerpt || 'Миниатюра работы';
        preview.replaceChildren(media);
        if (kind === 'video') preview.append(node('span', '▷', 'fb-preview-play'));
        previewButton.textContent = 'Предпросмотр загружен';
      }).catch(() => { previewButton.textContent = 'Предпросмотр недоступен'; })
        .finally(() => { if (previewButton.isConnected) previewButton.disabled = false; });
      };
    } else if (kind === 'audio' || kind === 'music') {
      const wave = node('div', undefined, 'fb-audio-wave'); wave.setAttribute('aria-hidden', 'true');
      appendArt(wave, 'waveform', 150); preview.append(wave);
    }
    const duration = work.duration_seconds ?? work.duration;
    if (duration !== undefined && duration !== null) preview.append(node('span', String(duration) + ' сек', 'fb-duration'));
    button.append(preview, node('strong', work.excerpt || work.prompt || work.model?.title || work.id), node('small', studioLabel(kind) + ' · ' + formatDateBucket(work.created_at), 'muted'));
    if (work.demo || work.model?.provider === 'demo') button.append(node('span', 'DEMO', 'fb-demo-badge'));
    button.onclick = onOpen;
    card.append(button);
    if (kind === 'image' || kind === 'video') card.append(previewButton);
    return card;
  }

  async function renderRecentWorks(host, kind, seq, source) {
    const title = source === 'hub' ? 'Последние проекты' : 'Недавние генерации';
    const head = node('div', undefined, 'fb-row-between');
    const all = node('button', source === 'hub' ? 'Все проекты →' : 'Смотреть все →', 'fb-pill-btn');
    all.type = 'button'; if (source === 'hub') all.id = 'r117-open-library'; all.onclick = () => void openLibrary(kind);
    head.append(node('h3', title), all); host.replaceChildren(head, node('p', 'Загрузка работ…', 'muted'));
    try {
      const data = await fetchWorksPage(kind, null);
      if (seq !== stateSeq || !host.isConnected || !isAuthenticated()) return;
      const items = data.items.sort((a,b) => String(b.created_at || '').localeCompare(String(a.created_at || ''))).slice(0, source === 'hub' ? 3 : 4);
      host.replaceChildren(head);
      if (!items.length) { host.append(node('p', 'Здесь появятся ваши сохранённые работы.', 'muted')); return; }
      const list = node('ul', undefined, 'fb-recent-grid');
      for (const work of items) list.append(workCard(work, seq, () => {
        const scroll = window.scrollY;
        const children = [...ensureHost('r117-studios-host', '#studio').childNodes];
        viewerReturn = () => {
          ++stateSeq; clearBlobUrls(); switchPanelOnly('studio');
          const studioHost = ensureHost('r117-studios-host', '#studio'); studioHost.replaceChildren(...children);
          studioHost.hidden = false;
          void renderRecentWorks(host, kind, stateSeq, source);
          const inlineJob = document.getElementById('r117-inline-job-host');
          if (inlineJob && activeJob && jobInStudio) renderJobCard(inlineJob, activeJob, stateSeq);
          requestAnimationFrame(() => window.scrollTo(0, scroll));
        };
        switchPanelOnly('work-library'); void openLibraryWork(work);
      }));
      host.append(list);
    } catch (error) {
      if (seq === stateSeq && host.isConnected) host.replaceChildren(head, node('p', error.message, 'notice'));
    }
  }

  async function loadOwnedMedia(box, status, work, seq) {
    try {
      const result = await apiRequest('/api/v1/works/' + encodeURIComponent(work.kind) + '/' + encodeURIComponent(work.id), {}, { binary: true });
      if (seq !== stateSeq || !box.isConnected || !isAuthenticated()) return;
      renderViewerMedia(box, status, work, result.blob, result.mime, result.disposition);
    } catch (error) { if (seq === stateSeq && box.isConnected) status.textContent = error.message; }
  }

  async function renderStudiosHub() {
    clearJobPoll(); clearBlobUrls(); attachmentCleanup?.(); jobInStudio = false;
    studioScreen = 'hub';
    const heading = document.querySelector('#studio > .fb-subhead h1');
    if (heading) heading.textContent = 'Студия';
    switchPanelOnly('studio');
    const hostEl = ensureHost('r117-studios-host', '#studio');
    toggleLegacyStudioNav(true);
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

      const headerCard = node('div', undefined, 'fb-card');
      const heading = node('h2', 'Генерация контента');
      const statusP = node('p', 'Выберите студию. Стоимость рассчитывается сервером перед запуском.', 'notice');
      statusP.id = 'r117-studio-status';
      headerCard.append(heading, statusP);

      const grid = node('div', undefined, 'fb-studio-grid');
      grid.id = 'r117-studio-grid';

      for (const st of STUDIOS) {
        const meta = studiosMeta.get(st.category);
        const count = meta?.model_count ?? models.filter(m => inferModelCategory(m) === st.category).length;
        const enabled = meta ? meta.enabled !== false : true;

        const btn = node('button', undefined, 'section-card fb-studio-card');
        btn.type = 'button';
        btn.dataset.r117Studio = st.category;
        if (!enabled) btn.dataset.studioDisabled = 'true';

        const artWrap = node('span', undefined, 'fb-studio-art');
        appendArt(artWrap, st.art, 58);

        const body = node('span', undefined, 'fb-studio-meta');
        body.append(node('strong', st.label));
        const sub = !enabled
          ? (meta?.empty_reason || 'Студия временно отключена')
          : count > 0
            ? st.desc
            : (meta?.empty_reason || 'Модели пока не подключены');
        body.append(node('small', sub));

        btn.append(artWrap, body, node('span', '›', 'fb-studio-arrow'));
        btn.onclick = () => void openStudio(st.category);
        grid.append(btn);
      }

      // Honest stub card for "Мастерская монтажа" (backend endpoint unavailable)
      const workshop = node('div', undefined, 'fb-card fb-workshop-card is-unavailable');
      const wsLeft = node('div', undefined, 'fb-workshop-left');
      appendArt(wsLeft, 'workshop3d', 52);
      const wsText = node('div', undefined, 'fb-workshop-text');
      const wsTitleRow = node('div', undefined, 'fb-row-between');
      wsTitleRow.append(node('strong', 'Мастерская монтажа'), node('span', 'Недоступно', 'fb-demo-badge'));
      wsText.append(wsTitleRow, node('small', 'Собирайте, режьте и улучшайте проекты', 'muted'));
      const wsButton = node('button', 'Открыть мастерскую · недоступно', 'fb-pill-btn');
      wsButton.type = 'button'; wsButton.disabled = true;
      workshop.append(wsLeft, wsText, wsButton);

      const libCard = node('div', undefined, 'fb-card fb-row-between');
      const libInfo = node('div');
      libInfo.append(node('strong', 'Последние проекты'), node('small', 'Сохранённые фото, видео, озвучка и треки', 'muted'));
      const libBtn = node('button', 'Библиотека моих работ →', 'fb-pill-btn');
      libBtn.type = 'button';
      libBtn.id = 'r117-open-library';
      libBtn.onclick = () => void openLibrary();
      libCard.append(libInfo, libBtn);

      const lower = node('div', undefined, 'fb-studio-lower');
      lower.append(workshop, libCard);
      hostEl.append(headerCard, grid, lower);
      void renderRecentWorks(libCard, 'all', seq, 'hub');
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(hostEl, error.message, () => void renderStudiosHub());
      }
    }
  }

  async function openStudio(category, { prefillDraft = null } = {}) {
    clearJobPoll(); clearBlobUrls(); attachmentCleanup?.(); jobInStudio = false;
    studioScreen = 'models';
    switchPanelOnly('studio');
    const hostEl = ensureHost('r117-studios-host', '#studio');
    toggleLegacyStudioNav(false);
    activeCategory = category;
    const heading = document.querySelector('#studio > .fb-subhead h1');
    if (heading) heading.textContent = studioTitle(category);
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
      const topBar = node('div', undefined, 'actions fb-subactions');
      const backBtn = node('button', '← К студиям', 'fb-pill-btn');
      backBtn.type = 'button';
      backBtn.onclick = () => void renderStudiosHub();
      topBar.append(backBtn);

      const headCard = node('div', undefined, 'fb-card');
      const headRow = node('div', undefined, 'fb-row-gap');
      appendArt(headRow, studioSpec(category).art, 42);
      const headTxt = node('div');
      headTxt.append(node('h2', `Студия: ${studioLabel(category)}`));
      const statusP = node('p', '', 'notice');
      statusP.id = 'r117-studio-status';
      headTxt.append(statusP);
      headRow.append(headTxt);
      headCard.append(headRow);
      hostEl.append(topBar, headCard);

      if (!studioEnabled || !matching.length) {
        const msg = !studioEnabled
          ? (studioMeta?.empty_reason || 'Студия временно отключена. Ранее созданные работы доступны в библиотеке.')
          : (studioMeta?.empty_reason || 'В этой студии пока нет доступных моделей.');
        setHubStatus(msg, false);
        const retryBtn = node('button', 'Обновить список', 'fb-pill-btn');
        retryBtn.type = 'button';
        retryBtn.onclick = () => void openStudio(category);
        hostEl.append(retryBtn);
        return;
      }

      setHubStatus('Выберите модель. Расчёт стоимости выполняет сервер после ввода параметров.');
      const list = node('ul', undefined, 'cards fb-model-list');
      list.id = 'r117-model-list';
      const titleCounts = new Map();
      for (const m of matching) {
        const t = m.display_name || m.title || m.id;
        titleCounts.set(t, (titleCounts.get(t) || 0) + 1);
      }

      for (const m of matching) {
        const li = document.createElement('li');
        li.className = 'fb-model-card';
        const displayTitle = m.display_name || m.title || m.id;
        const bindingId = m.binding_id || m.id;
        li.dataset.bindingId = bindingId;
        const info = node('div', undefined, 'fb-model-info');
        info.append(node('strong', displayTitle));
        if ((titleCounts.get(displayTitle) || 0) > 1 || m.binding_id) {
          info.append(node('small', `ID привязки: ${bindingId}`, 'muted'));
        }
        if (m.description) info.append(node('small', m.description, 'muted'));
        const chooseBtn = node('button', 'Выбрать модель', 'primary');
        chooseBtn.type = 'button';
        chooseBtn.onclick = () => void openModelCapabilityForm(m);
        li.append(info, chooseBtn);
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
      } else {
        await openModelCapabilityForm(matching[0]);
      }
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(hostEl, error.message, () => void openStudio(category), () => void renderStudiosHub());
      }
    }
  }

  /* ==================== DYNAMIC CAPABILITY FORM & UPLOADS (Screens 07, 08, 09; U10-U12) ==================== */

  async function openModelCapabilityForm(model, { prefillDraft = null } = {}) {
    clearJobPoll();
    studioScreen = 'editor';
    switchPanelOnly('studio');
    const hostEl = ensureHost('r117-studios-host', '#studio');
    toggleLegacyStudioNav(false);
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

  function openAttachmentSheet(fileInput, field) {
    const prev = document.getElementById('fb-attach-sheet-backdrop');
    if (prev) attachmentCleanup?.();

    const backdrop = node('div', undefined, 'fb-attach-backdrop fb-sheet-backdrop');
    backdrop.id = 'fb-attach-sheet-backdrop';
    const sheet = node('div', undefined, 'fb-attach-sheet fb-sheet');
    sheet.setAttribute('role', 'dialog');
    sheet.setAttribute('aria-modal', 'true');
    sheet.setAttribute('aria-label', 'Выбор вложения');

    const head = node('div', undefined, 'fb-row-between');
    head.append(node('h3', 'Прикрепить файл'));
    const closeBtn = node('button', '✕', 'fb-icon-btn');
    closeBtn.type = 'button';
    closeBtn.setAttribute('aria-label', 'Закрыть');
    const returnFocus = document.activeElement;
    const closeSheet = () => {
      document.removeEventListener('keydown', onSheetKey);
      backdrop.remove(); attachmentCleanup = null;
      if (returnFocus?.isConnected) returnFocus.focus();
    };
    const onSheetKey = event => {
      if (event.key === 'Escape') { event.preventDefault(); closeSheet(); }
      if (event.key === 'Tab') {
        const controls = [...sheet.querySelectorAll('button:not(:disabled)')];
        const first = controls[0], last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    };
    attachmentCleanup = closeSheet;
    document.addEventListener('keydown', onSheetKey);
    closeBtn.onclick = closeSheet;
    head.append(closeBtn);

    const tabs = node('div', undefined, 'fb-chip-tabs');
    const body = node('div', undefined, 'fb-sheet-body');
    const tabDefs = [
      { id: 'studio', label: 'Из студии' },
      { id: 'recent', label: 'Недавние' },
      { id: 'device', label: 'С устройства' },
    ];
    let currentTab = 'device';

    function renderTabContent() {
      body.replaceChildren();
      for (const btn of tabs.querySelectorAll('button')) {
        btn.dataset.active = btn.dataset.tab === currentTab ? 'true' : 'false';
      }
      if (currentTab === 'device') {
        body.append(node('p', `Поле «${field.title}». Допустимо до ${field.max_count || 1} файл(ов).`, 'muted'));
        if (field.allowed_mime?.length) {
          body.append(node('p', `Форматы: ${field.allowed_mime.join(', ')}`, 'muted'));
        }
        const pickBtn = node('button', 'Выбрать файл с устройства', 'primary');
        pickBtn.type = 'button';
        pickBtn.onclick = () => {
          closeSheet();
          fileInput.click();
        };
        body.append(pickBtn);
        for (const upload of draftUploads[field.name] || []) {
          body.append(node('p', '✓ ' + (upload.filename || upload.upload_id), 'fb-demo-badge'));
        }
      } else {
        const msg = currentTab === 'studio'
          ? 'Результаты студии пока нельзя использовать как вложения. Загрузите файл с устройства.'
          : 'Быстрый выбор из недавних вложений пока недоступен. Загрузите файл с устройства.';
        body.append(node('p', msg, 'notice'));
      }
    }

    for (const def of tabDefs) {
      const tBtn = node('button', def.label, 'fb-chip-btn');
      tBtn.type = 'button';
      tBtn.dataset.tab = def.id;
      tBtn.onclick = () => {
        currentTab = def.id;
        renderTabContent();
      };
      tabs.append(tBtn);
    }

    backdrop.onclick = event => {
      if (event.target === backdrop) closeSheet();
    };
    sheet.append(head, tabs, body);
    backdrop.append(sheet);
    document.body.append(backdrop);
    renderTabContent();
    closeBtn.focus();
  }

  function renderCapabilityEditor(hostEl, prefillDraft = null) {
    const model = activeModel;
    const bindingKey = model.binding_id || model.id;
    const displayTitle = model.display_name || model.title || bindingKey;

    hostEl.replaceChildren();
    hostEl.hidden = false;

    // Screen 07 Empty Stage + Author Sample Prompts (and Session Dialog bubbles for 08)
    const stageCard = node('div', undefined, 'fb-card fb-stage-card');
    if (sessionDialog.some(e => e.category === activeCategory)) {
      stageCard.append(node('h3', 'Диалог студии'));
      const feed = node('div', undefined, 'fb-dialog-feed');
      for (const entry of sessionDialog.filter(e => e.category === activeCategory && !(jobInStudio && e.jobId === activeJobId)).slice(-8)) {
        const bubble = node('div', undefined, 'fb-dialog-bubble');
        bubble.dataset.role = entry.role;
        bubble.append(node('strong', entry.role === 'user' ? 'Вы' : 'Студия'));
        if (entry.createdAt) bubble.append(node('small', new Date(entry.createdAt).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' }), 'muted'));
        bubble.append(node('p', entry.text));
        for (const reference of entry.references || []) bubble.append(node('small', 'Вложение: ' + reference, 'fb-demo-badge'));
        if (entry.jobId) {
          const openJobBtn = node('button', 'Статус задания →', 'fb-pill-btn');
          openJobBtn.type = 'button';
          openJobBtn.onclick = () => void openJob(entry.jobId);
          bubble.append(openJobBtn);
        }
        feed.append(bubble);
      }
      stageCard.append(feed);
    } else {
      const stageEmpty = node('div', undefined, 'fb-stage-empty');
      appendArt(stageEmpty, studioSpec(activeCategory).art, 144);
      stageEmpty.append(node('strong', studioHint(activeCategory)), node('small', studioExample(activeCategory), 'muted'));
      const prompts = SAMPLE_PROMPTS[activeCategory] || SAMPLE_PROMPTS.image;
      const chipRow = node('div', undefined, 'fb-prompt-chips');
      for (const sample of prompts) {
        const chip = node('button', sample, 'fb-chip-btn');
        chip.type = 'button';
        chip.onclick = () => {
          const promptField = document.getElementById('r117-field-prompt');
          if (promptField) {
            promptField.value = sample;
            promptField.dispatchEvent(new Event('input', { bubbles: true }));
            promptField.focus();
          }
        };
        chipRow.append(chip);
      }
      stageEmpty.append(chipRow);
      stageCard.append(stageEmpty);
    }

    const card = node('section', undefined, 'card fb-card fb-composer-card');
    card.id = 'r117-capability-card';
    const modelLabel = node('label', 'Модель', 'fb-composer-model');
    const modelSelect = document.createElement('select');
    modelSelect.id = 'r117-model-select';
    for (const candidate of activeModels) {
      const title = candidate.display_name || candidate.title || candidate.id;
      const duplicates = activeModels.filter(m => (m.display_name || m.title || m.id) === title).length > 1;
      const option = node('option', title + (duplicates ? ' · ' + (candidate.binding_id || candidate.id) : ''));
      option.value = candidate.binding_id || candidate.id; option.selected = option.value === bindingKey;
      modelSelect.append(option);
    }
    modelSelect.onchange = () => {
      saveDraftStorage(bindingKey);
      const next = activeModels.find(m => (m.binding_id || m.id) === modelSelect.value);
      if (next) void openModelCapabilityForm(next);
    };
    modelLabel.append(modelSelect);
    // Model shares the toolbar with schema-backed attachments and send.

    if (prefillDraft?.warnings?.length) {
      const warnBox = node('div', undefined, 'r114-preview-box');
      for (const w of prefillDraft.warnings) warnBox.append(node('p', w));
      card.append(warnBox);
    }

    const form = document.createElement('form');
    form.id = 'r117-capability-form';
    const parameters = node('details', undefined, 'fb-params-details fb-composer-parameters');
    parameters.append(node('summary', 'Параметры генерации'));
    const toolbar = node('div', undefined, 'fb-composer-toolbar');
    toolbar.append(modelLabel);
    const primaryField = activeSchemaFields.find(f => ['prompt', 'text', 'input'].includes(f.name));

    for (const field of activeSchemaFields) {
      const wrap = node('div', undefined, 'form-field');
      wrap.dataset.fieldName = field.name;

      if (['file', 'files', 'upload'].includes(field.type)) {
        renderUploadField(wrap, field, bindingKey);
        toolbar.append(wrap);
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
      if (field === primaryField) control.placeholder = studioPlaceholder(activeCategory);
      control.addEventListener('invalid', () => { parameters.open = true; }, true);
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
      if (field === primaryField) { wrap.classList.add('fb-composer-prompt'); form.prepend(wrap); }
      else parameters.append(wrap);
    }
    form.append(toolbar);
    if (parameters.childNodes.length > 1) form.append(parameters);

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
    const creative = node('section', undefined, 'fb-creative-area');
    const inlineJob = node('div'); inlineJob.id = 'r117-inline-job-host'; inlineJob.hidden = true;
    creative.append(stageCard, inlineJob, card);
    const recent = node('section', undefined, 'fb-card fb-recent-works');
    hostEl.append(creative, recent);
    void renderRecentWorks(recent, activeCategory, stateSeq, 'studio');
  }

  function renderUploadField(wrap, field, bindingKey) {
    const maxCount = field.max_count || 1;
    const headRow = node('div', undefined, 'fb-row-between');
    const label = node('label', `${field.title}${field.required_file ? ' *' : ''} (до ${maxCount})`);
    label.htmlFor = 'r117-upload-' + field.name;

    const input = document.createElement('input');
    input.id = 'r117-upload-' + field.name;
    input.type = 'file';
    if (field.allowed_mime?.length) input.accept = field.allowed_mime.join(',');

    const sheetBtn = node('button', '+ Вложение', 'fb-pill-btn');
    sheetBtn.type = 'button';
    sheetBtn.onclick = () => openAttachmentSheet(input, field);
    headRow.append(label, sheetBtn);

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
    wrap.append(headRow, input, uploadStatus, listBox);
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

    const quoteSeq = stateSeq;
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
      if (quoteSeq !== stateSeq) return;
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

    box.append(node('h3', 'Подтверждение запуска'));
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

    const confirmSeq = stateSeq;
    confirmPending = true;
    const btn = document.getElementById('r117-confirm-job-btn');
    if (btn) btn.disabled = true;
    setFormStatus('Подтверждение задания…');

    try {
      const promptSnap = String(draftParams?.prompt || draftParams?.text || draftParams?.input || '').trim();
      const job = await apiRequest('/api/v1/jobs', {
        method: 'POST',
        headers: { 'Idempotency-Key': confirmOp.key },
        body: payload,
      });
      if (!isAuthenticated()) return;
      if (confirmSeq !== stateSeq) { cfg.refreshWallet?.(); return; }
      const bindingKey = activeModel?.binding_id || activeModel?.id;
      const jId = job.id || job.job_id;
      if (promptSnap) {
        sessionDialog.push({ role: 'user', text: promptSnap, category: activeCategory, createdAt: new Date().toISOString(), references: Object.values(draftUploads).flat().map(upload => upload.filename || upload.upload_id) });
      }
      sessionDialog.push({
        role: 'assistant',
        text: JOB_STATE_LABELS[job.state] || 'Статус уточняется',
        jobId: jId,
        state: job.state, category: activeCategory, createdAt: new Date().toISOString(),
      });
      clearDraftStorage(bindingKey);
      invalidateQuote('Задание принято в обработку.');
      jobPollCount = 0;
      jobInStudio = true; activeJobId = jId;
      renderCapabilityEditor(ensureHost('r117-studios-host', '#studio'));
      await openJob(jId);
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

  /* ==================== JOB STATUS & SAFE AUTO-POLLING (Screen 08, U13) ==================== */

  function scheduleJobPoll(jobId, seq) {
    clearJobPoll();
    if (jobPollCount >= 20 || !isAuthenticated()) return;
    jobPollTimer = setTimeout(async () => {
      jobPollTimer = null;
      if (seq !== stateSeq || activeJobId !== jobId || !isAuthenticated()) return;
      jobPollCount++;
      try {
        const refreshed = await apiRequest('/api/v1/jobs/' + encodeURIComponent(jobId));
        if (seq !== stateSeq || activeJobId !== jobId || !isAuthenticated()) return;
        activeJob = refreshed;
        const hostEl = jobInStudio ? document.getElementById('r117-inline-job-host') : ensureHost('r117-job-host', '#library');
        if (!hostEl) return;
        renderJobCard(hostEl, refreshed, seq);
      } catch {
        // Keep manual refresh available on transient errors.
      }
    }, 1800);
  }

  async function openJob(jobId) {
    if (!jobId) return;
    clearJobPoll();
    const inline = jobInStudio && document.getElementById('r117-inline-job-host');
    switchPanelOnly(inline ? 'studio' : 'library');
    activeJobId = jobId;
    const hostEl = inline || ensureHost('r117-job-host', '#library');
    renderLoading(hostEl, 'Загрузка статуса задания…');
    const seq = ++stateSeq;

    try {
      const job = await apiRequest('/api/v1/jobs/' + encodeURIComponent(jobId));
      if (seq !== stateSeq || !isAuthenticated()) return;
      activeJob = job;
      renderJobCard(hostEl, job, seq);
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(hostEl, error.message, () => void openJob(jobId));
      }
    }
  }

  function renderJobCard(hostEl, job, seq = stateSeq) {
    for (const media of hostEl.querySelectorAll('audio, video')) { media.pause(); media.removeAttribute('src'); media.load(); }
    hostEl.replaceChildren();
    hostEl.hidden = false;

    const inline = hostEl.id === 'r117-inline-job-host';
    const card = node('article', undefined, inline ? 'fb-dialog-bubble fb-assistant-result' : 'card fb-card');
    card.id = 'r117-job-card';
    const state = job.state || 'queued';
    card.dataset.state = state;
    card.dataset.role = 'assistant';
    const entry = sessionDialog.find(e => e.jobId === job.id);
    if (entry) { entry.state = state; entry.text = JOB_STATE_LABELS[state] ?? state; }
    const messageHead = node('div', undefined, 'fb-assistant-heading');
    if (inline) {
      const avatar = node('span', '✦', 'fb-studio-avatar'); avatar.setAttribute('aria-hidden', 'true');
      messageHead.append(avatar);
    }
    messageHead.append(node(inline ? 'strong' : 'h2', 'Студия'));
    const timestamp = job.updated_at || job.created_at || entry?.createdAt;
    if (inline && timestamp && !Number.isNaN(new Date(timestamp).getTime())) {
      messageHead.append(node('time', new Date(timestamp).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' }), 'muted'));
    }
    messageHead.append(node('span', inline ? (JOB_STATE_LABELS[state] || 'Статус уточняется') : `Статус: ${JOB_STATE_LABELS[state] ?? state} (${state})`, 'fb-job-human-status'));
    const inlineMedia = node('div', undefined, 'fb-viewer-media-box');
    card.append(messageHead, inlineMedia);

    if (ACTIVE_JOB_STATES.has(state)) {
      const shimmer = node('div', undefined, 'fb-shimmer-card');
      shimmer.setAttribute('aria-hidden', 'true');
      card.append(shimmer);
      card.append(node('p', 'Генерация…', 'muted'));
      scheduleJobPoll(job.id, seq);
    } else {
      clearJobPoll();
      if (state === 'succeeded' || state === 'completed') {
        cfg.refreshWallet?.();
      }
    }

    if (job.demo || job.provider === 'demo') {
      card.append(node(
        'p',
        'DEMO-режим: синтетический тестовый результат (не ответ реального AI-провайдера).',
        'notice',
      ));
    }

    if (state === 'uncertain' || state === 'unknown' || job.reconciliation_required) {
      card.append(node(
        'p',
        'Результат операции пока неизвестен. Идёт сверка — не запускайте повторно, чтобы избежать дублирующего списания.',
        'notice',
      ));
    }

    if (job.quoted_cost !== undefined && job.quoted_cost !== null) {
      const financial = node('details', undefined, 'fb-params-details fb-job-financial-details');
      financial.append(node('summary', 'Стоимость и сведения'), node('p', `Котировка: ${job.quoted_cost} darkflow_token · Списано: ${job.charged_cost ?? '0'} · Возвращено: ${job.refunded_cost ?? '0'}`, 'muted'));
      card.append(financial);
    }

    const statusP = node('p', '', 'notice');
    statusP.id = 'r117-job-action-status';

    const actions = node('div', undefined, inline ? 'actions fb-inline-job-actions' : 'actions');
    const refreshBtn = node('button', 'Обновить статус', inline ? 'fb-pill-btn' : 'primary');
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
      libBtn.onclick = () => {
        const scroll = window.scrollY;
        const restoreStudio = jobInStudio ? () => {
          switchPanelOnly('studio'); renderCapabilityEditor(ensureHost('r117-studios-host', '#studio'));
          jobInStudio = true; activeJobId = job.id; activeJob = job;
          renderJobCard(document.getElementById('r117-inline-job-host'), job, stateSeq);
          requestAnimationFrame(() => window.scrollTo(0, scroll));
        } : null;
        if (job.work_id) {
          void openWorkDirect(job.category || activeCategory || 'image', job.work_id, { returnTo: restoreStudio });
        } else {
          void openLibrary(job.category || activeCategory || 'image');
        }
      };
      actions.append(libBtn);
    }

    const backBtn = node('button', '← К студиям');
    backBtn.type = 'button';
    backBtn.onclick = () => void renderStudiosHub();
    actions.append(backBtn);

    card.append(statusP, actions);
    hostEl.append(card);
    if (job.work_id && ['succeeded', 'completed'].includes(state)) {
      void loadOwnedMedia(inlineMedia, statusP, { id: job.work_id, kind: job.category || activeCategory }, seq);
    }
  }

  /* ==================== WORKS LIBRARY & VIEWERS (Screens 03, 10, 11; U14-U19) ==================== */

  async function openLibrary(kind = libraryKind, opts = {}) {
    clearJobPoll(); attachmentCleanup?.(); jobInStudio = false;
    libraryScreen = 'list';
    switchPanelOnly('work-library');
    if (typeof kind === 'object' && kind !== null) {
      opts = kind;
      kind = libraryKind;
    }
    viewerReturn = null;
    libraryKind = kind || 'all';
    if (!opts?.preserveState) {
      libraryCursor = null;
      libraryCursorHistory = [];
    }
    await loadLibraryPage(libraryCursor);
  }

  async function openWorkDirect(kind, workId, options = {}) {
    viewerReturn = typeof options.returnTo === 'function' ? options.returnTo : null;
    if (!workId) {
      await openLibrary(kind || libraryKind);
      return;
    }
    clearJobPoll();
    libraryKind = kind || 'image';
    libraryScreen = 'detail';
    switchPanelOnly('work-library');
    await openLibraryWork({ id: workId, kind: libraryKind });
  }

  async function loadLibraryPage(cursor = null) {
    libraryScreen = 'list';
    const heading = document.querySelector('#work-library > .fb-subhead h1');
    if (heading) heading.textContent = 'Библиотека';
    const hostEl = ensureHost('r117-library-host', '#work-library');
    clearBlobUrls();
    renderLoading(hostEl, 'Загрузка библиотеки работ…');
    const seq = ++stateSeq;

    try {
      const data = await fetchWorksPage(libraryKind, cursor);
      if (seq !== stateSeq || !isAuthenticated()) return;

      const rawItems = Array.isArray(data?.items) ? [...data.items] : [];
      if (librarySort === 'oldest') {
        rawItems.sort((a, b) => String(a.created_at || '').localeCompare(String(b.created_at || '')));
      } else {
        rawItems.sort((a, b) => String(b.created_at || '').localeCompare(String(a.created_at || '')));
      }

      hostEl.replaceChildren();
      hostEl.hidden = false;

      const tabs = node('div', undefined, 'actions fb-chip-tabs');
      tabs.id = 'r117-library-tabs';
      for (const st of [{ category: 'all', label: 'Все' }, ...STUDIOS]) {
        const tBtn = node('button', st.label, st.category === libraryKind ? 'primary fb-chip-btn' : 'fb-chip-btn');
        tBtn.type = 'button';
        tBtn.dataset.r117LibraryTab = st.category;
        tBtn.dataset.active = st.category === libraryKind ? 'true' : 'false';
        tBtn.onclick = () => void openLibrary(st.category);
        tabs.append(tBtn);
      }

      const controlsBar = node('div', undefined, 'fb-library-controls fb-row-between');
      const sortBtn = node('button', librarySort === 'oldest' ? 'Сортировка: Старые (на странице)' : 'Сортировка: Новые (на странице)', 'fb-pill-btn');
      sortBtn.type = 'button';
      sortBtn.onclick = () => {
        librarySort = librarySort === 'newest' ? 'oldest' : 'newest';
        void loadLibraryPage(cursor);
      };
      controlsBar.append(node('span', libraryKind === 'all' ? 'До 5 работ каждого типа на странице' : 'До 5 работ на странице', 'muted'), sortBtn, node('span', 'Группировка: По дате', 'fb-pill-btn'));
      sortBtn.title = 'Сортировка только загруженной страницы';

      const filters = node('details', undefined, 'fb-library-filters'); filters.open = true;
      filters.append(node('summary', 'Фильтры'), tabs);
      hostEl.append(controlsBar, filters);

      if (!rawItems.length) {
        const emptyBox = node('div', undefined, 'fb-card fb-stage-empty');
        appendArt(emptyBox, studioSpec(libraryKind).art, 48);
        emptyBox.append(node('strong', 'Работ пока нет'), node('p', 'В этом разделе ещё нет сохранённых генераций.', 'muted'));
        const createBtn = node('button', 'Создать в студии →', 'primary');
        createBtn.type = 'button';
        createBtn.onclick = () => {
          if (libraryKind === 'all') void renderStudiosHub();
          else void openStudio(libraryKind);
        };
        emptyBox.append(createBtn);
        hostEl.append(emptyBox);
      } else {
        const groups = new Map();
        for (const work of rawItems) {
          const date = formatDateBucket(work.created_at);
          if (!groups.has(date)) groups.set(date, []);
          groups.get(date).push(work);
        }
        const gallery = node('div', undefined, 'fb-library-groups'); gallery.id = 'r117-library-list';
        for (const [date, works] of groups) {
          const group = node('details', undefined, 'fb-card fb-date-group'); group.open = true;
          group.append(node('summary', date + ' · ' + works.length + ' на странице'));
          const list = node('ul', undefined, 'fb-library-list fb-media-grid');
          for (const work of works) list.append(workCard(work, seq, () => {
            libraryScrollY = window.scrollY; viewerReturn = null;
            void openLibraryWork(work);
          }));
          group.append(list); gallery.append(group);
        }
        hostEl.append(gallery);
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
      if (libraryScrollY > 0) {
        requestAnimationFrame(() => window.scrollTo(0, libraryScrollY));
      }
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(hostEl, error.message, () => void loadLibraryPage(cursor));
      }
    }
  }

  function renderViewerMedia(mediaBox, statusP, work, blob, mime, disposition) {
    const url = URL.createObjectURL(blob);
    mediaBlobUrls.add(url);

    const frame = node('div', undefined, 'fb-viewer-canvas fb-viewer-stage');
    let zoomLevel = 0; // 0: 100%, 1: zoom-150, 2: zoom-200

    if (mime.startsWith('video/')) {
      const video = document.createElement('video');
      video.controls = true;
      video.playsInline = true;
      video.className = 'fb-viewer-media';
      video.src = url;
      frame.append(video);
    } else if (mime.startsWith('audio/') || work.kind === 'audio' || work.kind === 'music') {
      const playerCard = node('div', undefined, 'fb-audio-player');
      appendArt(playerCard, work.kind === 'music' ? 'music3d' : 'speech3d', 44);
      const waveWrap = node('div', undefined, 'fb-audio-wave');
      waveWrap.setAttribute('aria-hidden', 'true');
      appendArt(waveWrap, 'waveform', 220);
      const audio = document.createElement('audio');
      audio.controls = true;
      audio.className = 'fb-viewer-audio';
      audio.src = url;
      audio.addEventListener('play', () => playerCard.classList.add('is-playing'));
      audio.addEventListener('pause', () => playerCard.classList.remove('is-playing'));
      audio.addEventListener('ended', () => playerCard.classList.remove('is-playing'));
      playerCard.append(waveWrap, audio);
      frame.append(playerCard);
    } else {
      const img = document.createElement('img');
      img.alt = 'Результат работы';
      img.className = 'fb-viewer-img';
      img.src = url;
      const zoomRow = node('div', undefined, 'actions fb-zoom-controls');
      const zoomOut = node('button', '−', 'fb-pill-btn');
      zoomOut.type = 'button';
      zoomOut.setAttribute('aria-label', 'Уменьшить масштаб');
      const zoomLabel = node('span', '100%', 'muted');
      const zoomIn = node('button', '+', 'fb-pill-btn');
      zoomIn.type = 'button';
      zoomIn.setAttribute('aria-label', 'Увеличить масштаб');
      function syncZoom() {
        img.classList.remove('zoom-150', 'zoom-200', 'is-zoom-150', 'is-zoom-200');
        if (zoomLevel === 1) {
          img.classList.add('zoom-150', 'is-zoom-150');
          zoomLabel.textContent = '150%';
        } else if (zoomLevel === 2) {
          img.classList.add('zoom-200', 'is-zoom-200');
          zoomLabel.textContent = '200%';
        } else {
          zoomLabel.textContent = '100%';
        }
      }
      zoomIn.onclick = () => { zoomLevel = Math.min(2, zoomLevel + 1); syncZoom(); };
      zoomOut.onclick = () => { zoomLevel = Math.max(0, zoomLevel - 1); syncZoom(); };
      zoomRow.append(zoomOut, zoomLabel, zoomIn);
      frame.append(img, zoomRow);
    }

    const dlBtn = node('button', 'Скачать файл', 'fb-pill-btn');
    dlBtn.type = 'button';
    dlBtn.onclick = () => {
      const link = document.createElement('a');
      link.href = url;
      const encodedName = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
      link.download = encodedName ? decodeURIComponent(encodedName) : (disposition.match(/filename="([^"]+)"/)?.[1] || `flowbridge-${work.id}`);
      link.click();
      statusP.textContent = 'Файл отправлен на скачивание.';
    };

    mediaBox.replaceChildren(frame, dlBtn);
  }

  async function openLibraryWork(workSummary) {
    libraryScreen = 'detail';
    clearJobPoll(); clearBlobUrls();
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
      const card = node('article', undefined, 'card fb-card fb-viewer-card');
      card.id = 'r117-work-detail';

      const head = node('div', undefined, 'fb-row-between');
      head.append(node('h2', work.model?.title || work.id));
      if (work.demo || work.model?.provider === 'demo') {
        head.append(node('span', 'DEMO', 'fb-demo-badge'));
      }
      const heading = document.querySelector('#work-library > .fb-subhead h1');
      if (heading) heading.textContent = { image: 'Просмотр изображения', video: 'Просмотр видео', audio: 'Просмотр озвучки', music: 'Просмотр музыки' }[work.kind || workSummary.kind] || 'Просмотр работы';
      card.append(head, node('p', studioLabel(work.kind || workSummary.kind) + ' · ' + (work.created_at ? new Date(work.created_at).toLocaleString('ru-RU') : 'Дата неизвестна'), 'muted'));

      if (work.demo || work.model?.provider === 'demo') {
        card.append(node(
          'p',
          'DEMO-режим: синтетический тестовый результат (не ответ реального AI-провайдера).',
          'notice',
        ));
      }
      const promptDetails = node('details', undefined, 'fb-params-details fb-viewer-prompt');
      promptDetails.open = true; promptDetails.append(node('summary', 'Промпт генерации'), node('p', work.prompt || '(без текста)'));
      const historical = node('details', undefined, 'fb-params-details');
      historical.append(node('summary', 'Стоимость и сведения'), node('p', `Историческая цена: ${formatHistoricalPrice(work.price)}`));
      card.append(historical);

      if (work.inputs) {
        const details = document.createElement('details');
        details.className = 'fb-params-details';
        details.append(node('summary', 'Параметры генерации'));
        details.append(node('p', `Параметры: ${JSON.stringify(work.inputs)}`, 'muted'));
        card.append(details);
      }

      const mediaBox = node('div', undefined, 'fb-viewer-media-box');
      const timelineBox = node('div');
      const statusP = node('p', '', 'notice');

      const actions = node('div', undefined, 'actions');
      const viewBtn = node('button', 'Открыть результат', 'fb-pill-btn');
      viewBtn.type = 'button';
      viewBtn.onclick = async () => {
        statusP.textContent = 'Загрузка результата…';
        try {
          const { blob, mime, disposition } = await apiRequest(
            '/api/v1/works/' + encodeURIComponent(work.kind || libraryKind) + '/' + encodeURIComponent(work.id),
            {},
            { binary: true },
          );
          if (seq !== stateSeq || !isAuthenticated() || !mediaBox.isConnected) return;
          renderViewerMedia(mediaBox, statusP, work, blob, mime, disposition);
          statusP.textContent = '';
        } catch (err) {
          if (isAuthenticated()) statusP.textContent = err.message;
        }
      };

      const timelineBtn = node('button', 'Таймлайн', 'fb-pill-btn');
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

      const backBtn = node('button', viewerReturn ? '← Назад' : '← К списку', 'fb-pill-btn');
      backBtn.type = 'button';
      backBtn.onclick = () => {
        clearBlobUrls();
        if (viewerReturn) { const go = viewerReturn; viewerReturn = null; go(); }
        else void loadLibraryPage(libraryCursor);
      };

      actions.append(viewBtn, timelineBtn, repeatBtn, backBtn);
        card.insertBefore(mediaBox, historical);
      card.insertBefore(promptDetails, historical);
      card.append(statusP, timelineBox, actions);
      hostEl.append(card);
      void loadOwnedMedia(mediaBox, statusP, { ...work, kind: work.kind || workSummary.kind }, seq);
    } catch (error) {
      if (seq === stateSeq && isAuthenticated()) {
        renderErrorWithRetry(hostEl, error.message, () => void openLibraryWork(workSummary));
      }
    }
  }

  function handleBack(panel) {
    clearJobPoll();
    if (panel === 'studio') {
      if (studioScreen === 'editor') {
        void renderStudiosHub();
        return true;
      }
      if (studioScreen === 'models') {
        void renderStudiosHub();
        return true;
      }
      return 'home';
    }
    if (panel === 'work-library' && libraryScreen === 'detail') {
      clearBlobUrls();
      if (viewerReturn) { const go = viewerReturn; viewerReturn = null; go(); }
      else void loadLibraryPage(libraryCursor);
      return true;
    }
    return false;
  }

  function suspend() {
    ++stateSeq;
    clearJobPoll();
    clearBlobUrls();
    attachmentCleanup?.();
  }

  function reset() {
    stateSeq++;
    clearJobPoll();
    attachmentCleanup?.();
    viewerReturn = null; jobInStudio = false;
    const sheet = document.getElementById('fb-attach-sheet-backdrop');
    if (sheet) sheet.remove();
    studioScreen = 'hub';
    libraryScreen = 'list';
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
    libraryScrollY = 0;
    sessionDialog = [];
    clearAllDraftStorage();
    clearBlobUrls();
    toggleLegacyStudioNav(true);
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
      selectPanel: options.selectPanel ?? null,
      refreshWallet: options.refreshWallet ?? null,
    };
  }

  window.R117StudiosUser = {
    init,
    openStudio,
    renderStudiosHub,
    openLibrary,
    openWorkDirect,
    openJob,
    handleBack,
    suspend,
    reset,
  };
})();
