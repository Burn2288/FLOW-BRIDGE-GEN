/* R1-22: User Support Hub (U31), Create with Image Attachments (U32), Ticket List (U33), Thread Detail & Open/Closed Reply (U34). */
'use strict';
(() => {
  const MAX_TEXT_CHARS = 2000;
  const MAX_TEXT_BYTES = 8000;
  const MAX_FILES = 3;
  const MAX_FILE_BYTES = 5 * 1024 * 1024;
  const MAX_TOTAL_BYTES = 15 * 1024 * 1024;
  const ALLOWED_MIMES = new Set(['image/jpeg', 'image/png', 'image/webp']);
  const CLOSED_COMPOSER_TEXT = 'Обращение закрыто. Ответ возможен после повторного открытия администратором';
  const ACCOUNT_DENIED_CODES = new Set(['AUTH_REQUIRED', 'SESSION_EXPIRED', 'ADMISSION_DENIED', 'ADMISSION_REVOKED', 'CONSENT_REQUIRED']);

  let mounted = false;
  let supportSeq = 0;
  let currentTicketId = null;
  let currentTicket = null;
  let listCursor = null;
  let lastTickets = [];
  let statusFilter = 'all'; // 'all' | 'open' | 'answered' | 'closed'
  let reportBanned = false;
  let cooldownRemaining = 0;

  let createAttachments = [];
  let createPending = false;
  let createOp = null;

  let replyAttachments = [];
  let replyPending = false;
  let replyOp = null;

  const attachmentUrls = new Set();
  const encoder = new TextEncoder();
  const el = id => document.getElementById(id);

  function host() {
    return window.__r122UserHost || null;
  }

  function readToken() {
    const h = host();
    if (h && typeof h.getToken === 'function') return h.getToken();
    try {
      const saved = JSON.parse(sessionStorage.getItem('miniapp.user.session') || 'null');
      return saved?.token || null;
    } catch {
      return null;
    }
  }

  function isAuthed() {
    const h = host();
    if (h && typeof h.isAuthenticated === 'function') return h.isAuthenticated();
    return Boolean(readToken());
  }

  function node(tag, text, className) {
    const n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (className) n.className = className;
    return n;
  }

  function clearAttachmentUrls() {
    for (const url of attachmentUrls) URL.revokeObjectURL(url);
    attachmentUrls.clear();
  }

  function formatBytes(bytes) {
    const n = Number(bytes);
    if (!Number.isFinite(n) || n < 0) return 'н/д';
    if (n < 1024) return `${n} Б`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} КиБ`;
    return `${(n / (1024 * 1024)).toFixed(2)} МиБ`;
  }

  function setStatus(message, isError = false) {
    const target = el('support-status');
    if (!target) return;
    target.textContent = message;
    target.dataset.error = isError ? 'true' : 'false';
  }

  async function supportRequest(path, options = {}, { binary = false } = {}) {
    if (!isAuthed()) throw Error('Откройте приложение заново из Telegram.');
    const tok = readToken();
    const h = host();
    const isForm = typeof FormData !== 'undefined' && options.body instanceof FormData;
    const headers = {
      'X-Contract-Version': 'r1',
      'X-Request-ID': crypto.randomUUID(),
      ...(!isForm && options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers ?? {}),
      ...(tok ? { Authorization: 'Bearer ' + tok } : {}),
    };
    let response;
    try {
      response = await fetch(path, { ...options, headers });
    } catch (error) {
      if (!(error instanceof TypeError)) throw error;
      throw Object.assign(Error('Нет связи с сервером. Проверьте подключение.'), { networkError: true });
    }
    if (binary && response.ok) {
      const blob = await response.blob();
      const mime = (response.headers.get('Content-Type') || blob.type || '').split(';')[0].trim().toLowerCase();
      if (!ALLOWED_MIMES.has(mime)) {
        throw Object.assign(Error('Неподдерживаемый формат вложения.'), { status: 415, code: 'UNSUPPORTED_MEDIA_TYPE' });
      }
      return { blob, mime };
    }
    const raw = await response.text();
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
      h?.offerConsent?.(docs);
      throw Object.assign(Error('Прочитайте документы и подтвердите согласие.'), { status: 428, documents: docs });
    }
    const code = body?.error?.code ?? body?.code ?? (raw && /^[A-Z0-9_]+$/.test(raw.trim()) ? raw.trim() : undefined);
    if (response.status === 401 || (response.status === 403 && ACCOUNT_DENIED_CODES.has(code))) {
      const err = Object.assign(Error(response.status === 401
        ? 'Откройте приложение заново из Telegram.'
        : 'Откройте бот и проверьте доступ к аккаунту.'), { status: response.status, code });
      h?.clearAccess?.(err);
      throw err;
    }
    if (!response.ok) {
      const retryHeader = Number(response.headers.get('Retry-After'));
      const remainingSeconds = body?.error?.remaining_seconds ?? (Number.isFinite(retryHeader) && retryHeader > 0 ? retryHeader : null);
      const serverMsg = body?.error?.message ?? body?.message;
      const msg = serverMsg || (
        code === 'REPORT_BANNED' ? 'Создание новых обращений ограничено (report_create). История и ответы в открытых обращениях доступны.'
        : code === 'TICKET_CLOSED' ? CLOSED_COMPOSER_TEXT
        : response.status === 429 ? 'Повторное обращение пока недоступно.'
        : response.status === 413 ? 'Размер изображения превышает допустимый лимит.'
        : response.status === 415 ? 'Допустимы только изображения JPEG, PNG или WebP.'
        : response.status === 404 ? 'Обращение или вложение не найдено.'
        : 'Не удалось выполнить операцию.'
      );
      throw Object.assign(Error(msg), { status: response.status, code, remainingSeconds });
    }
    return body?.data ?? body;
  }

  function validateMessageInput(text, attachments) {
    const trimmed = String(text ?? '').trim();
    if (!trimmed && (!attachments || !attachments.length)) {
      return { error: 'Введите текст обращения или прикрепите изображение.' };
    }
    if (trimmed) {
      if (trimmed.length > MAX_TEXT_CHARS) {
        return { error: `Текст обращения не должен превышать ${MAX_TEXT_CHARS} символов.` };
      }
      if (encoder.encode(trimmed).length > MAX_TEXT_BYTES) {
        return { error: `Текст обращения превышает ${MAX_TEXT_BYTES} байт UTF-8.` };
      }
      for (const ch of trimmed) {
        const cp = ch.codePointAt(0);
        if (cp < 32 && ch !== '\n' && ch !== '\t') {
          return { error: 'Текст содержит недопустимые управляющие символы.' };
        }
      }
    }
    if (attachments && attachments.length > MAX_FILES) {
      return { error: `Можно прикрепить не более ${MAX_FILES} изображений.` };
    }
    return { text: trimmed };
  }

  function validateSelectedFiles(files, existing) {
    if (existing.length + files.length > MAX_FILES) {
      return `Можно прикрепить максимум ${MAX_FILES} изображения к одному сообщению.`;
    }
    let totalBytes = existing.reduce((sum, item) => sum + Number(item.size || 0), 0);
    for (const file of files) {
      const mime = String(file.type || '').toLowerCase();
      if (mime && !ALLOWED_MIMES.has(mime)) {
        return `Файл ${file.name}: допустимы только изображения JPEG, PNG и WebP.`;
      }
      if (file.size <= 0 || file.size > MAX_FILE_BYTES) {
        return `Файл ${file.name} превышает ограничение 5 МиБ.`;
      }
      totalBytes += file.size;
    }
    if (totalBytes > MAX_TOTAL_BYTES) {
      return 'Суммарный размер вложений превышает 15 МиБ.';
    }
    return null;
  }

  async function uploadAttachments(files, existing, statusFn) {
    const err = validateSelectedFiles(files, existing);
    if (err) {
      statusFn(err, true);
      return existing;
    }
    const next = [...existing];
    for (const file of files) {
      statusFn(`Загрузка изображения ${file.name}…`, false);
      const fd = new FormData();
      fd.append('purpose', 'support');
      fd.append('file', file);
      const uploaded = await supportRequest('/api/v1/uploads', {
        method: 'POST',
        headers: { 'Idempotency-Key': crypto.randomUUID() },
        body: fd,
      });
      next.push({
        id: uploaded.id ?? uploaded.upload_id,
        name: file.name,
        mime: uploaded.mime ?? file.type,
        size: uploaded.size ?? file.size,
      });
    }
    statusFn('Изображения загружены.', false);
    return next;
  }

  function renderPolicyBanner() {
    const banner = el('r122-user-policy-banner');
    if (!banner) return;
    banner.replaceChildren();
    banner.append(node('p', 'Новое обращение: текст 1–2000 символов (до 8000 байт UTF-8) и/или до 3 изображений JPEG, PNG, WebP (до 5 МиБ каждое, до 15 МиБ суммарно).', 'muted'));
    if (reportBanned) {
      banner.append(node('p', 'Ограничение на создание новых обращений (scope: report_create). Просмотр истории и ответы в открытых обращениях доступны.', 'notice'));
    }
    if (cooldownRemaining > 0) {
      banner.append(node('p', `Повторное создание нового обращения доступно через ${cooldownRemaining} сек.`, 'notice'));
    }
  }

  function renderStagedList(containerId, items, onRemove, disabled) {
    const box = el(containerId);
    if (!box) return;
    box.replaceChildren();
    items.forEach((item, idx) => {
      const li = node('li');
      li.append(document.createTextNode(`${item.name} (${item.mime || 'image'}, ${formatBytes(item.size)}) `));
      const rm = node('button', 'Удалить');
      rm.type = 'button';
      rm.disabled = disabled;
      rm.onclick = () => onRemove(idx);
      li.append(rm);
      box.append(li);
    });
  }

  function updateSupportBadge() {
    // Answered tickets are not an unread-message count. No authoritative unread
    // count is exposed by this API, so keep the persistent navigation badge quiet.
    const badge = el('fb-support-badge');
    if (badge) {
      badge.textContent = '';
      badge.hidden = true;
    }
  }

  function updateCharCounter() {
    const counter = el('r122-user-char-counter');
    const ta = el('owner-support-text');
    if (!counter || !ta) return;
    const len = String(ta.value || '').length;
    counter.textContent = `${len} / ${MAX_TEXT_CHARS}`;
  }

  function ensureMounted() {
    const sec = el('support');
    if (!sec || mounted) return sec;
    mounted = true;

    const title = el('support-title') || node('h1', 'Поддержка');
    title.id = 'support-title';

    const banner = node('div', undefined, 'card fb-card');
    banner.id = 'r122-user-policy-banner';

    const createCard = node('section', undefined, 'card fb-card');
    createCard.id = 'r122-user-create-card';
    createCard.append(node('h2', 'Создать обращение'));

    const textLabel = sec.querySelector('label[for="owner-support-text"]') || node('label', 'Текст обращения');
    textLabel.htmlFor = 'owner-support-text';
    const textArea = el('owner-support-text') || node('textarea');
    textArea.id = 'owner-support-text';
    textArea.rows = 4;
    textArea.placeholder = 'Опишите ваш вопрос или проблему...';
    textArea.maxLength = MAX_TEXT_CHARS;
    textArea.addEventListener('input', updateCharCounter);

    const charCounter = node('small', `0 / ${MAX_TEXT_CHARS}`, 'muted fb-char-counter');
    charCounter.id = 'r122-user-char-counter';

    const fileField = node('div', undefined, 'form-field');
    const fileLabel = node('label', 'Прикрепить файл', 'fb-support-attach');
    fileLabel.htmlFor = 'r122-user-file-input';
    const fileInput = node('input');
    fileInput.id = 'r122-user-file-input';
    fileInput.type = 'file';
    fileInput.accept = 'image/jpeg,image/png,image/webp';
    fileInput.multiple = true;
    fileInput.onchange = async () => {
      const files = [...(fileInput.files || [])];
      fileInput.value = '';
      if (!files.length || !isAuthed()) return;
      try {
        createAttachments = await uploadAttachments(files, createAttachments, setStatus);
        renderCreateStaged();
      } catch (error) {
        setStatus(error.message, true);
      }
    };
    const stagedList = node('ul');
    stagedList.id = 'r122-user-staged-files';
    const limits = node('small', 'До 3 изображений JPEG, PNG, WebP · до 5 МиБ каждое · до 15 МиБ всего', 'muted fb-support-limits');
    fileField.append(fileLabel, fileInput, limits, stagedList);

    const createBtn = el('owner-support-create') || node('button', 'Отправить');
    createBtn.id = 'owner-support-create';
    createBtn.type = 'button';
    createBtn.className = 'primary';
    createBtn.onclick = () => void submitNewTicket();

    const refreshBtn = el('owner-support-refresh') || node('button', 'Обновить обращения');
    refreshBtn.id = 'owner-support-refresh';
    refreshBtn.type = 'button';
    refreshBtn.onclick = () => {
      if (isAuthed()) void loadTickets(false);
    };

    const createActions = node('div', undefined, 'actions');
    createActions.append(createBtn);
    const composer = node('div', undefined, 'fb-support-composer');
    composer.append(textLabel, textArea, charCounter);
    const composerFooter = node('div', undefined, 'fb-support-composer-footer');
    composerFooter.append(fileField, createActions);
    createCard.append(composer, composerFooter);

    const statusP = el('support-status') || node('p');
    statusP.id = 'support-status';
    statusP.className = 'notice';
    statusP.setAttribute('role', 'status');
    statusP.setAttribute('aria-live', 'polite');

    const listCard = node('section', undefined, 'card fb-card');
    listCard.id = 'r122-user-list-card';
    const listHeading = node('h2', 'Мои тикеты');
    listHeading.id = 'r122-user-tickets-heading';
    const listHeader = node('div', undefined, 'fb-support-list-header');
    listHeader.append(listHeading, refreshBtn);
    listCard.append(listHeader);

    const filterRow = node('div', undefined, 'fb-chip-tabs');
    filterRow.id = 'r122-user-status-filter';
    for (const f of [
      { id: 'all', label: 'Все статусы' },
      { id: 'open', label: 'Открыты' },
      { id: 'answered', label: 'С ответом' },
      { id: 'closed', label: 'Закрыты' },
    ]) {
      const fBtn = node('button', f.label, 'fb-chip-btn');
      fBtn.type = 'button';
      fBtn.dataset.filter = f.id;
      fBtn.dataset.active = f.id === statusFilter ? 'true' : 'false';
      fBtn.setAttribute('aria-pressed', fBtn.dataset.active);
      fBtn.onclick = () => {
        statusFilter = f.id;
        for (const b of filterRow.querySelectorAll('button')) {
          b.dataset.active = b.dataset.filter === statusFilter ? 'true' : 'false';
          b.setAttribute('aria-pressed', b.dataset.active);
        }
        renderFilteredTickets();
      };
      filterRow.append(fBtn);
    }

    const ticketList = el('owner-support-list') || node('ul');
    ticketList.id = 'owner-support-list';
    const moreBtn = node('button', 'Следующие обращения');
    moreBtn.id = 'r122-user-list-more';
    moreBtn.type = 'button';
    moreBtn.hidden = true;
    moreBtn.onclick = () => void loadTickets(true);
    const listScope = node('p', 'Фильтры применяются к загруженным обращениям.', 'muted');
    listScope.id = 'r122-user-list-scope';
    listCard.append(filterRow, listScope, ticketList, moreBtn);

    const detailCard = node('section', undefined, 'card fb-card');
    detailCard.id = 'r122-user-detail-card';
    detailCard.hidden = true;
    const detailHeader = node('h2', 'Обращение');
    detailHeader.id = 'r122-user-detail-title';
    const detailMeta = node('p', '', 'muted');
    detailMeta.id = 'r122-user-detail-meta';
    const backBtn = node('button', '← К списку обращений', 'fb-pill-btn');
    backBtn.id = 'r122-user-back-to-list';
    backBtn.type = 'button';
    backBtn.onclick = () => {
      currentTicketId = null;
      currentTicket = null;
      clearAttachmentUrls();
      detailCard.hidden = true;
    };

    const historyList = el('owner-support-history') || node('ul');
    historyList.id = 'owner-support-history';
    historyList.setAttribute('aria-label', 'Переписка');

    const replyForm = node('form', undefined, 'r114-subpanel');
    replyForm.id = 'r122-user-reply-form';
    replyForm.append(node('h3', 'Ответить в обращении'));
    const closedNotice = node('p', CLOSED_COMPOSER_TEXT, 'notice');
    closedNotice.id = 'r122-user-closed-notice';
    closedNotice.hidden = true;
    const replyLabel = node('label', 'Сообщение');
    replyLabel.htmlFor = 'r122-user-reply-text';
    const replyText = node('textarea');
    replyText.id = 'r122-user-reply-text';
    replyText.rows = 3;
    replyText.maxLength = MAX_TEXT_CHARS;
    const replyFileLabel = node('label', 'Добавить изображения (до 3)');
    replyFileLabel.htmlFor = 'r122-user-reply-file';
    const replyFile = node('input');
    replyFile.id = 'r122-user-reply-file';
    replyFile.type = 'file';
    replyFile.accept = 'image/jpeg,image/png,image/webp';
    replyFile.multiple = true;
    const replyStaged = node('ul');
    replyStaged.id = 'r122-user-reply-staged';
    replyFile.onchange = async () => {
      const files = [...(replyFile.files || [])];
      replyFile.value = '';
      if (!files.length || !isAuthed()) return;
      try {
        replyAttachments = await uploadAttachments(files, replyAttachments, setStatus);
        renderReplyStaged();
      } catch (error) {
        setStatus(error.message, true);
      }
    };
    const replySubmit = node('button', 'Отправить ответ', 'primary');
    replySubmit.id = 'r122-user-reply-submit';
    replySubmit.type = 'submit';
    replyForm.onsubmit = event => {
      event.preventDefault();
      void submitTicketReply();
    };
    const replyCounter = node('small', `0 / ${MAX_TEXT_CHARS}`, 'muted fb-support-reply-counter');
    replyCounter.id = 'r122-user-reply-counter';
    replyText.addEventListener('input', () => { replyCounter.textContent = `${String(replyText.value || '').length} / ${MAX_TEXT_CHARS}`; });
    replyForm.append(closedNotice, replyLabel, replyText, replyCounter, replyFileLabel, replyFile, replyStaged, replySubmit);
    detailCard.append(detailHeader, detailMeta, backBtn, historyList, replyForm);

    const subhead = sec.querySelector('.fb-subhead') || title;
    if (subhead.parentNode === sec) {
      for (const child of [...sec.children]) {
        if (child !== subhead) child.remove();
      }
      sec.append(banner, statusP, createCard, listCard, detailCard);
    } else {
      sec.replaceChildren(title, banner, statusP, createCard, listCard, detailCard);
    }
    updateCharCounter();
    renderPolicyBanner();
    return sec;
  }

  function renderCreateStaged() {
    renderStagedList('r122-user-staged-files', createAttachments, idx => {
      createAttachments.splice(idx, 1);
      renderCreateStaged();
    }, createPending);
  }

  function renderReplyStaged() {
    renderStagedList('r122-user-reply-staged', replyAttachments, idx => {
      replyAttachments.splice(idx, 1);
      renderReplyStaged();
    }, replyPending);
  }

  function matchesFilter(entry) {
    if (statusFilter === 'closed') return entry.status === 'closed';
    if (statusFilter === 'answered') return entry.status !== 'closed' && (entry.answered === true || entry.status === 'answered');
    if (statusFilter === 'open') return entry.status !== 'closed';
    return true;
  }

  function renderFilteredTickets() {
    const list = el('owner-support-list');
    if (!list) return;
    list.replaceChildren();
    const heading = el('r122-user-tickets-heading');
    if (heading) heading.textContent = `Мои тикеты (${lastTickets.length})`;
    const visible = lastTickets.filter(matchesFilter);
    for (const item of visible) list.append(renderTicketRow(item));
    if (!visible.length && lastTickets.length) {
      list.append(node('li', 'В загруженных обращениях нет тикетов с выбранным статусом.', 'muted'));
    }
  }

  function renderTicketRow(entry) {
    const li = node('li', undefined, 'fb-support-ticket');
    const isClosed = entry.status === 'closed';
    const hasAnswer = entry.answered === true || entry.status === 'answered';
    const statusText = isClosed ? 'Закрыто' : (entry.status === 'open' || entry.status === 'answered' ? 'Открыто' : String(entry.status || 'Статус недоступен'));
    const dateText = entry.created_at ? new Date(entry.created_at).toLocaleString('ru-RU') : '';
    const openBtn = node('button', undefined, 'fb-support-ticket-open');
    openBtn.type = 'button';
    openBtn.dataset.ticketId = entry.id;
    const icon = node('span', '…', 'fb-support-ticket-icon');
    icon.setAttribute('aria-hidden', 'true');
    const copy = node('span', undefined, 'fb-support-ticket-copy');
    const id = node('small', `#${String(entry.id)}`, 'muted fb-support-ticket-id');
    const firstMessage = Array.isArray(entry.messages) ? entry.messages.find(message => message.author !== 'operator') : null;
    const title = entry.subject || entry.body || entry.text || firstMessage?.body || 'Обращение в поддержку';
    copy.append(id, node('strong', String(title), 'fb-support-ticket-subject'));
    const meta = node('span', undefined, 'fb-support-ticket-meta');
    if (dateText) meta.append(node('small', dateText, 'muted'));
    if (hasAnswer) meta.append(node('span', 'Есть ответ', 'fb-status-pill'));
    copy.append(meta);
    const status = node('span', statusText, 'fb-status-pill fb-support-ticket-status');
    status.dataset.status = isClosed ? 'closed' : 'open';
    const arrow = node('span', '›', 'fb-support-ticket-arrow');
    arrow.setAttribute('aria-hidden', 'true');
    openBtn.append(icon, copy, status, arrow);
    openBtn.onclick = () => void openTicket(entry.id);
    li.append(openBtn);
    return li;
  }

  async function loadTickets(append = false) {
    ensureMounted();
    if (!isAuthed()) return;
    const seq = ++supportSeq;
    setStatus('Загрузка…', false);
    try {
      const qs = new URLSearchParams({ limit: '20' });
      if (append && listCursor) qs.set('cursor', listCursor);
      const data = await supportRequest('/api/v1/support?' + qs);
      if (seq !== supportSeq || !isAuthed()) return;
      if (data.report_ban !== undefined || data.report_banned !== undefined) {
        reportBanned = Boolean(data.report_ban?.active ?? data.report_banned);
      }
      if (data.cooldown !== undefined || data.cooldown_remaining !== undefined) {
        cooldownRemaining = Number(data.cooldown?.remaining_seconds ?? data.cooldown_remaining ?? 0) || 0;
      }
      const items = data.items ?? data.tickets ?? [];
      lastTickets = append ? [...lastTickets, ...items] : [...items];
      updateSupportBadge(lastTickets);
      renderFilteredTickets();
      listCursor = data.next_cursor ?? null;
      const scope = el('r122-user-list-scope');
      if (scope) scope.textContent = `Загружено: ${lastTickets.length}${listCursor || data.has_more ? ' · есть ещё обращения' : ''}. Фильтры применяются к загруженным обращениям.`;
      el('r122-user-list-more').hidden = !listCursor && !data.has_more;
      if (!append && !items.length) {
        setStatus('Обращений пока нет.', false);
      } else {
        setStatus('', false);
      }
      renderPolicyBanner();
    } catch (error) {
      if (seq === supportSeq && isAuthed()) {
        setStatus(error.message, true);
      }
    }
  }

  function renderThreadAttachment(att) {
    const wrap = node('div');
    const attId = att.id ?? att.attachment_id;
    const btn = node('button', `Открыть изображение (${att.mime_type ?? att.mime ?? 'image'}, ${formatBytes(att.byte_size ?? att.size)})`);
    btn.type = 'button';
    btn.dataset.attachmentId = attId;
    const preview = node('div');
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        const { blob } = await supportRequest('/api/v1/support/attachments/' + encodeURIComponent(attId), {}, { binary: true });
        const url = URL.createObjectURL(blob);
        attachmentUrls.add(url);
        const img = document.createElement('img');
        img.src = url;
        img.alt = `Вложение ${attId}`;
        img.className = 'broadcast-media-preview';
        const dl = document.createElement('a');
        dl.href = url;
        dl.download = `attachment-${attId}`;
        dl.textContent = 'Скачать';
        preview.replaceChildren(img, dl);
      } catch (error) {
        preview.replaceChildren(node('p', error.message, 'error'));
      } finally {
        btn.disabled = false;
      }
    };
    wrap.append(btn, preview);
    return wrap;
  }

  function renderTicketDetail(detail) {
    const ticket = detail?.ticket ? { ...detail.ticket, messages: detail.messages ?? detail.ticket.messages ?? [] } : detail;
    currentTicket = ticket;
    currentTicketId = ticket.id;
    clearAttachmentUrls();
    const isClosed = ticket.status === 'closed';
    el('r122-user-detail-title').textContent = `Обращение #${String(ticket.id).slice(0, 8)}`;
    el('r122-user-detail-meta').textContent = `Статус: ${isClosed ? 'Закрыто (closed)' : (ticket.status === 'open' || ticket.status === 'answered' ? 'Открыто (open)' : String(ticket.status || 'н/д'))}${ticket.created_at ? ' · ' + new Date(ticket.created_at).toLocaleString('ru-RU') : ''}`;

    const hist = el('owner-support-history');
    hist.replaceChildren();
    for (const m of ticket.messages ?? []) {
      const li = node('li', undefined, 'fb-support-msg');
      li.dataset.author = m.author === 'operator' ? 'operator' : 'user';
      const prefix = m.author === 'operator' ? 'Поддержка: ' : 'Вы: ';
      li.append(node('strong', prefix), node('p', m.body ?? ''));
      if (m.created_at) li.append(node('small', new Date(m.created_at).toLocaleString('ru-RU'), 'muted'));
      for (const att of m.attachments ?? []) {
        li.append(renderThreadAttachment(att));
      }
      hist.append(li);
    }

    el('r122-user-closed-notice').textContent = CLOSED_COMPOSER_TEXT;
    el('r122-user-closed-notice').hidden = !isClosed;
    el('r122-user-reply-text').disabled = isClosed || replyPending;
    el('r122-user-reply-file').disabled = isClosed || replyPending;
    el('r122-user-reply-submit').disabled = isClosed || replyPending;
    el('r122-user-detail-card').hidden = false;
  }

  async function openTicket(ticketId) {
    ensureMounted();
    if (!isAuthed()) return;
    const seq = ++supportSeq;
    setStatus('Загрузка переписки…', false);
    try {
      const detail = await supportRequest('/api/v1/support/' + encodeURIComponent(ticketId) + '?limit=50');
      if (seq !== supportSeq || !isAuthed()) return;
      renderTicketDetail(detail);
      setStatus('', false);
    } catch (error) {
      if (seq === supportSeq && isAuthed()) setStatus(error.message, true);
    }
  }

  async function submitNewTicket() {
    ensureMounted();
    if (!isAuthed() || createPending) return;
    const parsed = validateMessageInput(el('owner-support-text').value, createAttachments);
    if (parsed.error) {
      setStatus(parsed.error, true);
      return;
    }
    const attachmentIds = createAttachments.map(a => a.id);
    const seed = JSON.stringify({ body: parsed.text, attachment_ids: attachmentIds });
    if (!createOp || createOp.seed !== seed) {
      createOp = { seed, id: crypto.randomUUID() };
    }
    const currentOp = createOp;
    createPending = true;
    el('owner-support-create').disabled = true;
    el('owner-support-text').disabled = true;
    el('r122-user-file-input').disabled = true;
    renderCreateStaged();

    try {
      const created = await supportRequest('/api/v1/support', {
        method: 'POST',
        headers: { 'Idempotency-Key': currentOp.id },
        body: JSON.stringify({
          body: parsed.text,
          attachment_ids: attachmentIds,
          request_id: currentOp.id,
        }),
      });
      if (!isAuthed()) return;
      createOp = null;
      cooldownRemaining = 0;
      el('owner-support-text').value = '';
      updateCharCounter();
      createAttachments = [];
      renderCreateStaged();
      renderPolicyBanner();
      const ticketId = created?.id ?? created?.ticket?.id;
      await loadTickets(false);
      if (ticketId) await openTicket(ticketId);
      setStatus('Обращение отправлено.', false);
    } catch (error) {
      if (!isAuthed()) return;
      if (error.code === 'REPORT_BANNED') {
        reportBanned = true;
        renderPolicyBanner();
      }
      if (error.status === 429 && error.remainingSeconds) {
        cooldownRemaining = error.remainingSeconds;
        renderPolicyBanner();
        setStatus(`Повторное обращение доступно через ${cooldownRemaining} сек.`, true);
      } else {
        setStatus(error.message, true);
      }
    } finally {
      createPending = false;
      const locked = !isAuthed();
      if (el('owner-support-create')) el('owner-support-create').disabled = locked;
      if (el('owner-support-text')) el('owner-support-text').disabled = locked;
      if (el('r122-user-file-input')) el('r122-user-file-input').disabled = locked;
      renderCreateStaged();
    }
  }

  async function submitTicketReply() {
    if (!isAuthed() || !currentTicketId || replyPending) return;
    if (currentTicket?.status === 'closed') {
      setStatus(CLOSED_COMPOSER_TEXT, true);
      return;
    }
    const parsed = validateMessageInput(el('r122-user-reply-text').value, replyAttachments);
    if (parsed.error) {
      setStatus(parsed.error, true);
      return;
    }
    const attachmentIds = replyAttachments.map(a => a.id);
    const seed = JSON.stringify({ ticket_id: currentTicketId, body: parsed.text, attachment_ids: attachmentIds });
    if (!replyOp || replyOp.seed !== seed) {
      replyOp = { seed, id: crypto.randomUUID() };
    }
    const currentOp = replyOp;
    replyPending = true;
    el('r122-user-reply-submit').disabled = true;
    el('r122-user-reply-text').disabled = true;
    el('r122-user-reply-file').disabled = true;
    renderReplyStaged();

    try {
      await supportRequest('/api/v1/support/' + encodeURIComponent(currentTicketId) + '/messages', {
        method: 'POST',
        headers: { 'Idempotency-Key': currentOp.id },
        body: JSON.stringify({
          body: parsed.text,
          attachment_ids: attachmentIds,
          request_id: currentOp.id,
        }),
      });
      if (!isAuthed()) return;
      replyOp = null;
      el('r122-user-reply-text').value = '';
      if (el('r122-user-reply-counter')) el('r122-user-reply-counter').textContent = `0 / ${MAX_TEXT_CHARS}`;
      replyAttachments = [];
      renderReplyStaged();
      await openTicket(currentTicketId);
      setStatus('Ответ отправлен.', false);
    } catch (error) {
      if (!isAuthed()) return;
      if (error.code === 'TICKET_CLOSED' || error.status === 409) {
        if (currentTicket) currentTicket.status = 'closed';
        if (error.code === 'TICKET_CLOSED') {
          await openTicket(currentTicketId);
        }
      }
      setStatus(error.message, true);
    } finally {
      replyPending = false;
      const isClosed = currentTicket?.status === 'closed';
      const locked = !isAuthed() || isClosed;
      if (el('r122-user-reply-submit')) el('r122-user-reply-submit').disabled = locked;
      if (el('r122-user-reply-text')) el('r122-user-reply-text').disabled = locked;
      if (el('r122-user-reply-file')) el('r122-user-reply-file').disabled = locked;
      renderReplyStaged();
    }
  }

  function refreshBadge() {
    if (!isAuthed()) return;
    supportRequest('/api/v1/support?limit=20')
      .then(data => {
        if (!isAuthed()) return;
        const items = data.items ?? data.tickets ?? [];
        updateSupportBadge(items);
      })
      .catch(() => {});
  }

  function handleBack(panel) {
    if (panel === 'support' && currentTicketId) {
      currentTicketId = null;
      currentTicket = null;
      clearAttachmentUrls();
      if (el('r122-user-detail-card')) el('r122-user-detail-card').hidden = true;
      return true;
    }
    return false;
  }

  function load() {
    ensureMounted();
    if (!isAuthed()) return;
    if (currentTicketId) {
      void openTicket(currentTicketId);
    } else {
      void loadTickets(false);
    }
  }

  function reset() {
    supportSeq++;
    currentTicketId = null;
    currentTicket = null;
    listCursor = null;
    lastTickets = [];
    statusFilter = 'all';
    reportBanned = false;
    cooldownRemaining = 0;
    createAttachments = [];
    replyAttachments = [];
    createOp = null;
    replyOp = null;
    createPending = false;
    replyPending = false;
    clearAttachmentUrls();
    updateSupportBadge([]);
    if (el('owner-support-text')) el('owner-support-text').value = '';
    updateCharCounter();
    if (el('r122-user-reply-text')) el('r122-user-reply-text').value = '';
    if (el('owner-support-list')) el('owner-support-list').replaceChildren();
    if (el('owner-support-history')) el('owner-support-history').replaceChildren();
    if (el('r122-user-staged-files')) el('r122-user-staged-files').replaceChildren();
    if (el('r122-user-reply-staged')) el('r122-user-reply-staged').replaceChildren();
    if (el('r122-user-detail-card')) el('r122-user-detail-card').hidden = true;
    if (el('support-status')) el('support-status').textContent = '';
    renderPolicyBanner();
  }

  window.R122SupportUser = { load, reset, refreshBadge, handleBack };
})();
