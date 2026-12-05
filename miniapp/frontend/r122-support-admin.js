/* R1-22: Admin General Settings Hub (A73), Support Inbox & Ticket Detail (A78-A79), Cooldown Policy (A80), Report-Ban List & Confirmation (A81-A82). */
'use strict';
(() => {
  const host = window.__r114AdminHost;
  if (!host) return;

  const ALLOWED_IMAGE_MIMES = new Set(['image/jpeg', 'image/png', 'image/webp']);
  const CLOSED_REPLY_NOTICE = 'Обращение закрыто. Повторно откройте его отдельной командой, чтобы отправить ответ.';

  let settingsBuilt = false;
  let inboxBuilt = false;
  let cooldownBuilt = false;
  let bansBuilt = false;

  let inboxSeq = 0;
  let inboxCursor = null;
  let ticketCurrent = null;
  let replyOp = null;
  let statusOp = null;
  let pendingStatusTarget = null;

  let cooldownSeq = 0;
  let cooldownPolicy = null;
  let cooldownPreviewDraft = null;
  let cooldownOp = null;

  let bansSeq = 0;
  let bansCursor = null;
  let banConfirmTarget = null;
  let banOp = null;

  const attachmentUrls = new Set();
  const el = id => document.getElementById(id);

  function node(tag, text, className) {
    const n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (className) n.className = className;
    return n;
  }

  function setStatus(id, message, isError = false) {
    const target = el(id);
    if (!target) return;
    target.textContent = message;
    target.dataset.error = isError ? 'true' : 'false';
  }

  function formatError(error) {
    const code = error?.code ? ` · ${error.code}` : '';
    if (error?.code === 'TICKET_CLOSED') {
      return `Обращение закрыто (409 · TICKET_CLOSED). ${CLOSED_REPLY_NOTICE}`;
    }
    if (error?.code === 'AMBIGUOUS_USERNAME') {
      return 'Username неоднозначен в базе (409 · AMBIGUOUS_USERNAME). Используйте числовой Telegram ID.';
    }
    if (error?.status === 409) {
      return `Конфликт ревизий или состояния (409${code}). Обновите данные и проверьте изменение заново.`;
    }
    if (error?.status === 422) {
      return `Ошибка проверки данных (422${code}). Проверьте корректность заполненных полей.`;
    }
    if (error?.status === 404) {
      return `Запись или вложение не найдены (404${code}).`;
    }
    if (error?.status === 410) {
      return `Срок хранения вложения истёк (410${code}).`;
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

  function clearAttachmentUrls() {
    for (const url of attachmentUrls) URL.revokeObjectURL(url);
    attachmentUrls.clear();
  }

  function readAdminToken() {
    if (typeof host.getToken === 'function') return host.getToken();
    try {
      const saved = JSON.parse(sessionStorage.getItem('miniapp.admin.session') || 'null');
      return saved?.token || null;
    } catch {
      return null;
    }
  }

  async function fetchAdminAttachmentBlob(attachmentId) {
    const path = '/api/v1/support/attachments/' + encodeURIComponent(attachmentId);
    if (typeof host.adminBlob === 'function') return host.adminBlob(path);
    const tok = readAdminToken();
    const response = await fetch(path, {
      headers: {
        'X-Contract-Version': 'r1',
        'X-Request-ID': crypto.randomUUID(),
        ...(tok ? { Authorization: 'Bearer ' + tok } : {}),
      },
    });
    if (response.status === 401 || response.status === 403) {
      await host.adminRequest('/api/v1/session');
      throw Object.assign(Error('Доступ отозван.'), { status: response.status });
    }
    if (!response.ok) {
      let body = null;
      try { body = await response.json(); } catch { body = null; }
      throw Object.assign(Error(body?.error?.message || 'Не удалось загрузить вложение.'), {
        status: response.status,
        code: body?.error?.code,
      });
    }
    const blob = await response.blob();
    const mime = (response.headers.get('Content-Type') || blob.type || '').split(';')[0].trim().toLowerCase();
    if (!ALLOWED_IMAGE_MIMES.has(mime)) {
      throw Object.assign(Error('Неподдерживаемый тип вложения для предпросмотра.'), { status: 415, code: 'UNSUPPORTED_MEDIA_TYPE' });
    }
    return { blob, mime };
  }

  function formatBytes(bytes) {
    const n = Number(bytes);
    if (!Number.isFinite(n) || n < 0) return 'н/д';
    if (n < 1024) return `${n} Б`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} КиБ`;
    return `${(n / (1024 * 1024)).toFixed(2)} МиБ`;
  }

  /* ==================== A73: GENERAL SETTINGS HUB ==================== */

  function ensureSettingsHub() {
    const sec = el('admin-settings');
    if (!sec || settingsBuilt) return sec;
    settingsBuilt = true;

    const h1 = node('h1', 'Общие настройки');
    h1.tabIndex = -1;
    const lead = node('p', 'Юридические документы, очередь обращений, cooldown и report-ban', 'lead');
    const notice = node('p', 'Действия поддержки и ограничений строго локализованы по предметным областям.', 'notice');
    const grid = node('div', undefined, 'section-grid');

    const cards = [
      ['legal', 'Юридические документы', 'Пользовательское соглашение и политика (единая authority)', false],
      ['support-inbox', 'Очередь обращений', 'Входящие обращения, вложения, ответы и статус open/closed', false],
      ['support-cooldown', 'Cooldown новых обращений', 'Настройка паузы (0..1440 минут) для новых обращений', false],
      ['report-bans', 'Report-ban список', 'Локальное ограничение только на создание новых обращений (report_create)', false],
      ['notifications', 'Группы уведомлений (R1-23 — вне текущего этапа)', 'Маршруты уведомлений недоступны в данном этапе', true],
    ];

    for (const [targetRoute, title, sub, disabled] of cards) {
      const btn = node('button', undefined, 'section-card');
      btn.type = 'button';
      if (disabled) {
        btn.disabled = true;
        btn.setAttribute('aria-disabled', 'true');
      } else {
        btn.dataset.route = targetRoute;
        btn.onclick = () => host.navigateAdmin(targetRoute);
      }
      const span = node('span');
      span.append(node('strong', title), node('small', sub));
      if (disabled) {
        btn.append(span);
      } else {
        const arrow = node('span', '›');
        arrow.setAttribute('aria-hidden', 'true');
        btn.append(span, arrow);
      }
      grid.append(btn);
    }

    sec.replaceChildren(h1, lead, notice, grid);
    return sec;
  }

  function loadSettingsHub() {
    ensureSettingsHub();
  }

  /* ==================== A78 & A79: SUPPORT INBOX & TICKET DETAIL ==================== */

  function resetTicketDetail() {
    ticketCurrent = null;
    replyOp = null;
    statusOp = null;
    pendingStatusTarget = null;
    clearAttachmentUrls();
    if (el('r122-ticket-card')) el('r122-ticket-card').hidden = true;
    if (el('r122-ticket-meta')) el('r122-ticket-meta').replaceChildren();
    if (el('r122-ticket-messages')) el('r122-ticket-messages').replaceChildren();
    if (el('r122-reply-text')) el('r122-reply-text').value = '';
    if (el('r122-ticket-status-confirm')) el('r122-ticket-status-confirm').hidden = true;
    if (el('r122-ticket-status-reason')) el('r122-ticket-status-reason').value = '';
    if (el('r122-ticket-status-check')) el('r122-ticket-status-check').checked = false;
    if (el('r122-ticket-status-submit')) el('r122-ticket-status-submit').disabled = true;
  }

  function ensureInboxView() {
    const sec = el('admin-support-inbox');
    if (!sec || inboxBuilt) return sec;
    inboxBuilt = true;

    const h1 = node('h1', 'Очередь обращений');
    h1.tabIndex = -1;
    const lead = node('p', 'Просмотр обращений, безопасных вложений, ответы оператора и управление статусом', 'lead');

    const toolbar = node('div', undefined, 'r114-toolbar');
    const filterField = node('div', undefined, 'form-field');
    const filterLabel = node('label', 'Статус обращения');
    filterLabel.htmlFor = 'r122-inbox-status';
    const filterSel = node('select');
    filterSel.id = 'r122-inbox-status';
    filterSel.append(
      new Option('Все обращения', ''),
      new Option('Открытые (open)', 'open'),
      new Option('Закрытые (closed)', 'closed'),
    );
    filterSel.onchange = () => {
      inboxCursor = null;
      void loadInbox(false);
    };
    filterField.append(filterLabel, filterSel);

    const actions = node('div', undefined, 'actions');
    const reloadBtn = node('button', 'Обновить очередь');
    reloadBtn.id = 'r122-inbox-reload';
    reloadBtn.type = 'button';
    reloadBtn.onclick = () => {
      inboxCursor = null;
      void loadInbox(false);
    };
    const bansBtn = node('button', 'Report-ban список →');
    bansBtn.id = 'r122-inbox-to-bans';
    bansBtn.type = 'button';
    bansBtn.onclick = () => host.navigateAdmin('report-bans');
    actions.append(reloadBtn, bansBtn);
    toolbar.append(filterField, actions);

    const status = node('p', '', 'notice');
    status.id = 'r122-inbox-status-text';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');

    const list = node('div', undefined, 'r114-list');
    list.id = 'r122-inbox-list';

    const moreBtn = node('button', 'Следующие обращения');
    moreBtn.id = 'r122-inbox-more';
    moreBtn.type = 'button';
    moreBtn.hidden = true;
    moreBtn.onclick = () => void loadInbox(true);

    const card = node('section', undefined, 'card');
    card.id = 'r122-ticket-card';
    card.hidden = true;
    const cardTitle = node('h2', 'Карточка обращения');
    cardTitle.id = 'r122-ticket-title';
    const cardMeta = node('div');
    cardMeta.id = 'r122-ticket-meta';

    const msgBox = node('div', undefined, 'r114-list');
    msgBox.id = 'r122-ticket-messages';

    const replyForm = node('form', undefined, 'r114-subpanel');
    replyForm.id = 'r122-reply-form';
    replyForm.append(node('h3', 'Ответ оператора'));
    const replyNotice = node('p', '', 'notice');
    replyNotice.id = 'r122-reply-closed-notice';
    replyNotice.hidden = true;
    const replyField = node('div', undefined, 'form-field');
    const replyLabel = node('label', 'Текст ответа (1–2000 символов)');
    replyLabel.htmlFor = 'r122-reply-text';
    const replyText = node('textarea');
    replyText.id = 'r122-reply-text';
    replyText.rows = 4;
    replyText.maxLength = 2000;
    replyField.append(replyLabel, replyText);
    const replySubmit = node('button', 'Отправить ответ', 'primary');
    replySubmit.id = 'r122-reply-submit';
    replySubmit.type = 'submit';
    replyForm.onsubmit = event => {
      event.preventDefault();
      void sendOperatorReply();
    };
    replyForm.append(replyNotice, replyField, replySubmit);

    const statusPanel = node('div', undefined, 'r114-subpanel');
    statusPanel.id = 'r122-ticket-status-panel';
    statusPanel.append(node('h3', 'Управление статусом (open / closed)'));
    const statusActions = node('div', undefined, 'actions');
    const toggleStatusBtn = node('button', 'Закрыть обращение');
    toggleStatusBtn.id = 'r122-ticket-toggle-status';
    toggleStatusBtn.type = 'button';
    toggleStatusBtn.onclick = () => openTicketStatusConfirm();
    const banLinkBtn = node('button', 'Report-ban пользователя →');
    banLinkBtn.id = 'r122-ticket-ban-link';
    banLinkBtn.type = 'button';
    banLinkBtn.onclick = () => {
      if (!ticketCurrent) return;
      banConfirmTarget = {
        user_id: ticketCurrent.owner_id ?? ticketCurrent.user_id,
        telegram_id: ticketCurrent.telegram_id ?? null,
        active: Boolean(ticketCurrent.report_banned),
        revision: String(ticketCurrent.report_ban_revision ?? '0'),
      };
      host.navigateAdmin('report-bans');
    };
    const closeCardBtn = node('button', 'К списку обращений');
    closeCardBtn.id = 'r122-ticket-close-card';
    closeCardBtn.type = 'button';
    closeCardBtn.onclick = () => resetTicketDetail();
    statusActions.append(toggleStatusBtn, banLinkBtn, closeCardBtn);

    const confirmBox = node('div', undefined, 'r114-preview-box');
    confirmBox.id = 'r122-ticket-status-confirm';
    confirmBox.hidden = true;
    const confirmSummary = node('p', '');
    confirmSummary.id = 'r122-ticket-status-summary';
    const reasonField = node('div', undefined, 'form-field');
    const reasonLabel = node('label', 'Причина изменения статуса (обязательно)');
    reasonLabel.htmlFor = 'r122-ticket-status-reason';
    const reasonInp = node('input');
    reasonInp.id = 'r122-ticket-status-reason';
    reasonInp.maxLength = 200;
    reasonInp.required = true;
    reasonField.append(reasonLabel, reasonInp);
    const checkLabel = node('label');
    const checkInp = node('input');
    checkInp.type = 'checkbox';
    checkInp.id = 'r122-ticket-status-check';
    const checkText = node('span', 'Подтверждаю изменение статуса обращения');
    checkText.id = 'r122-ticket-status-check-label';
    checkLabel.append(checkInp, checkText);
    const confirmBtns = node('div', undefined, 'actions');
    const submitStatusBtn = node('button', 'Подтвердить статус', 'primary');
    submitStatusBtn.id = 'r122-ticket-status-submit';
    submitStatusBtn.type = 'button';
    submitStatusBtn.disabled = true;
    checkInp.onchange = () => {
      submitStatusBtn.disabled = !checkInp.checked || !pendingStatusTarget;
    };
    submitStatusBtn.onclick = () => void submitTicketStatus();
    const cancelStatusBtn = node('button', 'Отмена');
    cancelStatusBtn.type = 'button';
    cancelStatusBtn.onclick = () => {
      confirmBox.hidden = true;
      pendingStatusTarget = null;
    };
    confirmBtns.append(submitStatusBtn, cancelStatusBtn);
    confirmBox.append(confirmSummary, reasonField, checkLabel, confirmBtns);

    statusPanel.append(statusActions, confirmBox);
    card.append(cardTitle, cardMeta, msgBox, replyForm, statusPanel);
    sec.replaceChildren(h1, lead, toolbar, status, list, moreBtn, card);
    return sec;
  }

  function ticketStatusLabel(status) {
    if (status === 'closed') return 'Закрыто (closed)';
    if (status === 'open') return 'Открыто (open)';
    return String(status || 'open');
  }

  function renderInboxRow(t) {
    const card = node('article', undefined, 'card r114-item-card');
    card.dataset.ticketId = t.id;
    const status = t.status === 'closed' ? 'closed' : 'open';
    const answered = t.answered === true || t.status === 'answered' ? ' · Есть ответ' : '';
    card.append(node('h2', `Обращение ${String(t.id).slice(0, 8)}… · ${ticketStatusLabel(status)}${answered}`));
    const ownerInfo = [
      t.telegram_id ? `Telegram ID: ${t.telegram_id}` : '',
      t.owner_id || t.user_id ? `User: ${t.owner_id ?? t.user_id}` : '',
      t.created_at ? `Создано: ${t.created_at}` : '',
    ].filter(Boolean).join(' · ');
    if (ownerInfo) card.append(node('p', ownerInfo, 'muted'));
    if (t.last_message_preview || t.preview) {
      card.append(node('p', String(t.last_message_preview ?? t.preview)));
    }
    const actions = node('div', undefined, 'actions');
    const openBtn = node('button', 'Открыть карточку');
    openBtn.type = 'button';
    openBtn.dataset.action = 'open-ticket';
    openBtn.dataset.ticketId = t.id;
    openBtn.onclick = () => void openTicketDetail(t.id);
    actions.append(openBtn);
    card.append(actions);
    return card;
  }

  async function loadInbox(append = false) {
    ensureInboxView();
    if (!host.isAuthenticated()) {
      setStatus('r122-inbox-status-text', 'Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++inboxSeq;
    setStatus('r122-inbox-status-text', 'Загрузка очереди обращений…');
    try {
      const qs = new URLSearchParams({ limit: '20' });
      const statusFilter = el('r122-inbox-status')?.value ?? '';
      if (statusFilter) qs.set('status', statusFilter);
      if (append && inboxCursor) qs.set('cursor', inboxCursor);
      const data = await host.adminRequest('/api/v1/admin/support?' + qs);
      if (seq !== inboxSeq || !host.isAuthenticated() || host.getRoute() !== 'support-inbox') return;

      const items = data.items ?? data.tickets ?? [];
      const list = el('r122-inbox-list');
      if (!append) list.replaceChildren();
      if (!append && !items.length) {
        list.append(node('p', 'Обращений по выбранному фильтру пока нет.', 'muted'));
      } else {
        for (const t of items) list.append(renderInboxRow(t));
      }
      inboxCursor = data.next_cursor ?? null;
      el('r122-inbox-more').hidden = !inboxCursor;
      setStatus('r122-inbox-status-text', 'Очередь обращений загружена.');
    } catch (error) {
      if (seq === inboxSeq && host.isAuthenticated()) {
        setStatus('r122-inbox-status-text', formatError(error), true);
      }
    }
  }

  function renderAttachmentItem(att) {
    const wrap = node('div', undefined, 'r114-field-row');
    const attId = att.id ?? att.attachment_id;
    const mime = att.mime_type ?? att.mime ?? 'image';
    const size = formatBytes(att.byte_size ?? att.size);
    wrap.append(node('p', `Вложение ${String(attId).slice(0, 8)}… · ${mime} · ${size}`, 'muted'));
    const previewContainer = node('div');
    const actions = node('div', undefined, 'actions');
    const loadBtn = node('button', 'Показать вложение');
    loadBtn.type = 'button';
    loadBtn.dataset.attachmentId = attId;
    loadBtn.onclick = async () => {
      loadBtn.disabled = true;
      try {
        const { blob } = await fetchAdminAttachmentBlob(attId);
        const url = URL.createObjectURL(blob);
        attachmentUrls.add(url);
        const img = document.createElement('img');
        img.src = url;
        img.alt = `Вложение ${attId}`;
        img.className = 'broadcast-media-preview';
        const dl = document.createElement('a');
        dl.href = url;
        dl.download = `support-${attId}`;
        dl.textContent = 'Скачать файл';
        previewContainer.replaceChildren(img, dl);
      } catch (error) {
        previewContainer.replaceChildren(node('p', formatError(error), 'error'));
      } finally {
        loadBtn.disabled = false;
      }
    };
    actions.append(loadBtn);
    wrap.append(actions, previewContainer);
    return wrap;
  }

  function renderTicketDetail(ticket) {
    ticketCurrent = ticket;
    clearAttachmentUrls();
    const isClosed = ticket.status === 'closed';
    el('r122-ticket-title').textContent = `Обращение ${ticket.id}`;
    const meta = el('r122-ticket-meta');
    meta.replaceChildren(
      node('p', `Статус: ${ticketStatusLabel(ticket.status)} · Ревизия статуса: ${ticket.status_revision ?? ticket.revision ?? '0'}`),
      node('p', `Пользователь: ${ticket.owner_id ?? ticket.user_id ?? 'н/д'}${ticket.telegram_id ? ` (Telegram ID: ${ticket.telegram_id})` : ''} · Создано: ${ticket.created_at ?? 'н/д'}`, 'muted'),
    );
    if (ticket.closed_at) {
      meta.append(node('p', `Закрыто: ${ticket.closed_at}`, 'muted'));
    }

    const msgBox = el('r122-ticket-messages');
    msgBox.replaceChildren();
    const messages = ticket.messages ?? [];
    if (!messages.length) {
      msgBox.append(node('p', 'Сообщений в истории пока нет.', 'muted'));
    } else {
      for (const m of messages) {
        const mCard = node('article', undefined, 'card');
        const authorLabel = m.author === 'operator' ? 'Оператор' : 'Пользователь';
        mCard.append(node('p', `${authorLabel} · ${m.created_at ?? ''}`, 'muted'));
        if (m.body) mCard.append(node('p', m.body));
        for (const att of m.attachments ?? []) {
          mCard.append(renderAttachmentItem(att));
        }
        msgBox.append(mCard);
      }
    }

    el('r122-reply-closed-notice').textContent = CLOSED_REPLY_NOTICE;
    el('r122-reply-closed-notice').hidden = !isClosed;
    el('r122-reply-text').disabled = isClosed;
    el('r122-reply-submit').disabled = isClosed;

    const toggleBtn = el('r122-ticket-toggle-status');
    toggleBtn.textContent = isClosed ? 'Повторно открыть обращение' : 'Закрыть обращение';
    el('r122-ticket-status-confirm').hidden = true;
    el('r122-ticket-status-check').checked = false;
    el('r122-ticket-status-submit').disabled = true;
    pendingStatusTarget = null;

    el('r122-ticket-card').hidden = false;
  }

  async function openTicketDetail(ticketId) {
    ensureInboxView();
    if (!host.isAuthenticated()) return;
    const seq = ++inboxSeq;
    setStatus('r122-inbox-status-text', `Загрузка обращения ${ticketId}…`);
    try {
      const detail = await host.adminRequest('/api/v1/admin/support/' + encodeURIComponent(ticketId) + '?limit=50');
      if (seq !== inboxSeq || !host.isAuthenticated()) return;
      const ticket = detail?.ticket ? { ...detail.ticket, messages: detail.messages ?? detail.ticket.messages ?? [] } : detail;
      renderTicketDetail(ticket);
      setStatus('r122-inbox-status-text', 'Карточка обращения загружена.');
    } catch (error) {
      if (seq === inboxSeq && host.isAuthenticated()) {
        setStatus('r122-inbox-status-text', formatError(error), true);
      }
    }
  }

  async function sendOperatorReply() {
    if (!ticketCurrent || ticketCurrent.status === 'closed') {
      setStatus('r122-inbox-status-text', CLOSED_REPLY_NOTICE, true);
      return;
    }
    const bodyText = el('r122-reply-text').value.trim();
    if (!bodyText || bodyText.length > 2000) {
      setStatus('r122-inbox-status-text', 'Введите текст ответа от 1 до 2000 символов.', true);
      return;
    }
    const payloadSeed = { ticket_id: ticketCurrent.id, body: bodyText };
    replyOp = opKey(replyOp, payloadSeed);
    const currentOp = replyOp;
    const payload = { ...payloadSeed, request_id: currentOp.key };

    await runMutation(async () => {
      setStatus('r122-inbox-status-text', 'Сохранение ответа оператора…');
      try {
        await host.adminRequest('/api/v1/admin/support/reply', {
          method: 'POST',
          headers: { 'Idempotency-Key': currentOp.key },
          body: JSON.stringify(payload),
        });
        if (!host.isAuthenticated()) return;
        replyOp = null;
        el('r122-reply-text').value = '';
        await openTicketDetail(ticketCurrent.id);
        setStatus('r122-inbox-status-text', 'Ответ оператора сохранён.');
      } catch (error) {
        if (!host.isAuthenticated()) return;
        setStatus('r122-inbox-status-text', formatError(error), true);
        if (error?.code === 'TICKET_CLOSED') {
          await openTicketDetail(ticketCurrent.id);
        }
      }
    });
  }

  function openTicketStatusConfirm() {
    if (!ticketCurrent) return;
    const isClosed = ticketCurrent.status === 'closed';
    pendingStatusTarget = isClosed ? 'open' : 'closed';
    const actionText = isClosed ? 'повторное открытие (open)' : 'закрытие (closed)';
    el('r122-ticket-status-summary').textContent =
      `Текущий статус: ${ticketStatusLabel(ticketCurrent.status)} → Новый статус: ${ticketStatusLabel(pendingStatusTarget)} · ревизия ${ticketCurrent.status_revision ?? ticketCurrent.revision ?? '0'}`;
    el('r122-ticket-status-check-label').textContent = ` Подтверждаю ${actionText} обращения`;
    el('r122-ticket-status-reason').value = '';
    el('r122-ticket-status-check').checked = false;
    el('r122-ticket-status-submit').disabled = true;
    el('r122-ticket-status-confirm').hidden = false;
    el('r122-ticket-status-reason').focus();
  }

  async function submitTicketStatus() {
    if (!ticketCurrent || !pendingStatusTarget || !el('r122-ticket-status-check').checked) return;
    const reason = el('r122-ticket-status-reason').value.trim();
    if (!reason) {
      setStatus('r122-inbox-status-text', 'Укажите причину изменения статуса.', true);
      return;
    }
    const payload = {
      status: pendingStatusTarget,
      expected_revision: String(ticketCurrent.status_revision ?? ticketCurrent.revision ?? '0'),
      reason,
    };
    statusOp = opKey(statusOp, { id: ticketCurrent.id, ...payload });
    const currentOp = statusOp;
    await runMutation(async () => {
      setStatus('r122-inbox-status-text', 'Обновление статуса обращения…');
      try {
        await host.adminRequest('/api/v1/admin/support/' + encodeURIComponent(ticketCurrent.id) + '/status', {
          method: 'POST',
          headers: { 'Idempotency-Key': currentOp.key },
          body: JSON.stringify(payload),
        });
        if (!host.isAuthenticated()) return;
        statusOp = null;
        pendingStatusTarget = null;
        await loadInbox(false);
        await openTicketDetail(ticketCurrent.id);
        setStatus('r122-inbox-status-text', 'Статус обращения обновлён.');
      } catch (error) {
        if (host.isAuthenticated()) setStatus('r122-inbox-status-text', formatError(error), true);
      }
    });
  }

  /* ==================== A80: REPORT COOLDOWN POLICY ==================== */

  function invalidateCooldownPreview() {
    cooldownPreviewDraft = null;
    if (el('r122-cooldown-preview-box')) el('r122-cooldown-preview-box').hidden = true;
    if (el('r122-cooldown-confirm-check')) el('r122-cooldown-confirm-check').checked = false;
    if (el('r122-cooldown-save-btn')) el('r122-cooldown-save-btn').disabled = true;
  }

  function ensureCooldownView() {
    const sec = el('admin-support-cooldown');
    if (!sec || cooldownBuilt) return sec;
    cooldownBuilt = true;

    const h1 = node('h1', 'Cooldown новых обращений');
    h1.tabIndex = -1;
    const lead = node('p', 'Общее ограничение частоты создания новых обращений для бота и Mini App', 'lead');
    const notice = node('p', 'Ограничение применяется ТОЛЬКО к созданию новых обращений. Чтение истории и ответы в открытых обращениях не блокируются. 0 минут — отключено.', 'notice');

    const status = node('p', '', 'notice');
    status.id = 'r122-cooldown-status';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');

    const currentBox = node('div', undefined, 'card');
    currentBox.id = 'r122-cooldown-current';

    const form = node('form', undefined, 'card');
    form.id = 'r122-cooldown-form';
    form.append(node('h2', 'Изменить cooldown'));

    const minField = node('div', undefined, 'form-field');
    const minLabel = node('label', 'Пауза между новыми обращениями, минут (0..1440)');
    minLabel.htmlFor = 'r122-cooldown-minutes';
    const minInput = node('input');
    minInput.id = 'r122-cooldown-minutes';
    minInput.type = 'number';
    minInput.min = '0';
    minInput.max = '1440';
    minInput.step = '1';
    minInput.required = true;
    minField.append(minLabel, minInput);

    const reasonField = node('div', undefined, 'form-field');
    const reasonLabel = node('label', 'Причина изменения (обязательно)');
    reasonLabel.htmlFor = 'r122-cooldown-reason';
    const reasonInput = node('input');
    reasonInput.id = 'r122-cooldown-reason';
    reasonInput.maxLength = 200;
    reasonInput.required = true;
    reasonField.append(reasonLabel, reasonInput);

    minInput.oninput = invalidateCooldownPreview;
    reasonInput.oninput = invalidateCooldownPreview;

    const actions = node('div', undefined, 'actions');
    const previewBtn = node('button', 'Предпросмотр изменения', 'primary');
    previewBtn.id = 'r122-cooldown-preview-btn';
    previewBtn.type = 'button';
    previewBtn.onclick = () => previewCooldownChange();
    const reloadBtn = node('button', 'Обновить с сервера');
    reloadBtn.id = 'r122-cooldown-reload';
    reloadBtn.type = 'button';
    reloadBtn.onclick = () => void loadCooldown();
    actions.append(previewBtn, reloadBtn);

    const previewBox = node('div', undefined, 'r114-preview-box');
    previewBox.id = 'r122-cooldown-preview-box';
    previewBox.hidden = true;
    const previewDetails = node('div');
    previewDetails.id = 'r122-cooldown-preview-details';
    const confirmLabel = node('label');
    const confirmCheck = node('input');
    confirmCheck.type = 'checkbox';
    confirmCheck.id = 'r122-cooldown-confirm-check';
    confirmLabel.append(confirmCheck, document.createTextNode(' Подтверждаю сохранение нового cooldown для бота и Mini App'));
    const saveBtn = node('button', 'Сохранить cooldown', 'primary');
    saveBtn.id = 'r122-cooldown-save-btn';
    saveBtn.type = 'submit';
    saveBtn.disabled = true;
    confirmCheck.onchange = () => {
      saveBtn.disabled = !confirmCheck.checked || !cooldownPreviewDraft;
    };
    previewBox.append(node('h3', 'Предпросмотр политики cooldown'), previewDetails, confirmLabel, saveBtn);

    form.onsubmit = event => {
      event.preventDefault();
      void saveCooldownChange();
    };
    form.append(minField, reasonField, actions, previewBox);

    sec.replaceChildren(h1, lead, notice, status, currentBox, form);
    return sec;
  }

  function renderCurrentCooldown(policy) {
    cooldownPolicy = policy;
    const box = el('r122-cooldown-current');
    if (!box) return;
    const mins = policy.cooldown_minutes ?? 0;
    box.replaceChildren(
      node('h2', 'Текущая настройка'),
      node('p', `Cooldown: ${mins} мин. (${mins === 0 ? 'отключено' : `${mins * 60} сек.`}) · Ревизия: ${policy.revision ?? '0'}`),
      node('p', `Обновлено: ${policy.updated_at ?? 'н/д'}`, 'muted'),
    );
    el('r122-cooldown-minutes').value = String(mins);
  }

  async function loadCooldown() {
    ensureCooldownView();
    if (!host.isAuthenticated()) {
      setStatus('r122-cooldown-status', 'Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++cooldownSeq;
    setStatus('r122-cooldown-status', 'Загрузка политики cooldown…');
    invalidateCooldownPreview();
    try {
      const policy = await host.adminRequest('/api/v1/admin/report-policy');
      if (seq !== cooldownSeq || !host.isAuthenticated() || host.getRoute() !== 'support-cooldown') return;
      renderCurrentCooldown(policy);
      setStatus('r122-cooldown-status', 'Политика cooldown загружена.');
    } catch (error) {
      if (seq === cooldownSeq && host.isAuthenticated()) {
        setStatus('r122-cooldown-status', formatError(error), true);
      }
    }
  }

  function previewCooldownChange() {
    if (!cooldownPolicy) {
      setStatus('r122-cooldown-status', 'Сначала загрузите текущую настройку cooldown.', true);
      return;
    }
    const raw = el('r122-cooldown-minutes').value.trim();
    const reason = el('r122-cooldown-reason').value.trim();
    if (!/^\d+$/.test(raw)) {
      setStatus('r122-cooldown-status', 'Укажите целое число минут от 0 до 1440.', true);
      return;
    }
    const mins = Number(raw);
    if (!Number.isSafeInteger(mins) || mins < 0 || mins > 1440) {
      setStatus('r122-cooldown-status', 'Значение cooldown должно быть от 0 до 1440 минут.', true);
      return;
    }
    if (!reason) {
      setStatus('r122-cooldown-status', 'Укажите причину изменения cooldown.', true);
      return;
    }
    cooldownPreviewDraft = {
      cooldown_minutes: mins,
      expected_revision: String(cooldownPolicy.revision ?? '0'),
      reason,
    };
    const details = el('r122-cooldown-preview-details');
    details.replaceChildren(
      node('p', `Было: ${cooldownPolicy.cooldown_minutes ?? 0} мин. → Станет: ${mins} мин. (${mins === 0 ? 'отключено' : 'действует на новые обращения'})`),
      node('p', `Ревизия CAS: ${cooldownPreviewDraft.expected_revision} · Причина: ${reason}`, 'muted'),
    );
    el('r122-cooldown-confirm-check').checked = false;
    el('r122-cooldown-save-btn').disabled = true;
    el('r122-cooldown-preview-box').hidden = false;
    setStatus('r122-cooldown-status', 'Предпросмотр готов. Подтвердите сохранение.');
  }

  async function saveCooldownChange() {
    if (!cooldownPreviewDraft || !el('r122-cooldown-confirm-check').checked) return;
    const payload = cooldownPreviewDraft;
    cooldownOp = opKey(cooldownOp, payload);
    const currentOp = cooldownOp;
    await runMutation(async () => {
      setStatus('r122-cooldown-status', 'Сохранение политики cooldown…');
      try {
        const updated = await host.adminRequest('/api/v1/admin/report-policy', {
          method: 'PUT',
          headers: { 'Idempotency-Key': currentOp.key },
          body: JSON.stringify(payload),
        });
        if (!host.isAuthenticated()) return;
        cooldownOp = null;
        invalidateCooldownPreview();
        el('r122-cooldown-reason').value = '';
        renderCurrentCooldown(updated);
        setStatus('r122-cooldown-status', `Cooldown обновлён: ${updated.cooldown_minutes} мин. (ревизия ${updated.revision}).`);
      } catch (error) {
        if (host.isAuthenticated()) setStatus('r122-cooldown-status', formatError(error), true);
      }
    });
  }

  /* ==================== A81 & A82: REPORT-BAN LIST & CONFIRMATION ==================== */

  function resetBanConfirm() {
    banConfirmTarget = null;
    banOp = null;
    if (el('r122-ban-confirm-panel')) el('r122-ban-confirm-panel').hidden = true;
    if (el('r122-ban-reason')) el('r122-ban-reason').value = '';
    if (el('r122-ban-confirm-check')) el('r122-ban-confirm-check').checked = false;
    if (el('r122-ban-confirm-btn')) el('r122-ban-confirm-btn').disabled = true;
  }

  function openBanConfirm(target) {
    banConfirmTarget = target;
    banOp = null;
    const willBan = !target.active;
    el('r122-ban-confirm-title').textContent = willBan
      ? 'Подтверждение ограничения report_create'
      : 'Подтверждение снятия ограничения report_create';
    const details = el('r122-ban-confirm-details');
    details.replaceChildren(
      node('p', `Пользователь: ${target.user_id}${target.telegram_id ? ` · Telegram ID: ${target.telegram_id}` : ''}`),
      node('p', `Было: ${target.active ? 'Активен бан новых обращений (report_create)' : 'Ограничения report_create нет'}`),
      node('p', `Станет: ${willBan ? 'Запрещено создание новых обращений (только report_create)' : 'Ограничение report_create снято'}`),
      node('p', 'Область действия: ТОЛЬКО создание новых обращений (scope: report_create). Не является глобальным баном, не блокирует сервис, баланс, чтение истории и ответы в открытых обращениях.', 'notice'),
    );
    el('r122-ban-reason').value = '';
    el('r122-ban-confirm-check').checked = false;
    el('r122-ban-confirm-btn').textContent = willBan ? 'Заблокировать report_create' : 'Снять report-ban';
    el('r122-ban-confirm-btn').disabled = true;
    el('r122-ban-confirm-panel').hidden = false;
    el('r122-ban-reason').focus();
  }

  function ensureReportBansView() {
    const sec = el('admin-report-bans');
    if (!sec || bansBuilt) return sec;
    bansBuilt = true;

    const h1 = node('h1', 'Report-ban список');
    h1.tabIndex = -1;
    const lead = node('p', 'Ограничение исключительно на создание новых обращений (scope: report_create)', 'lead');
    const notice = node('p', 'Report-ban не блокирует аккаунт, баланс, генерацию, просмотр истории и ответы в открытых обращениях.', 'notice');

    const status = node('p', '', 'notice');
    status.id = 'r122-bans-status';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');

    const lookupForm = node('form', undefined, 'card');
    lookupForm.id = 'r122-ban-lookup-form';
    lookupForm.append(node('h2', 'Найти пользователя для ограничения'));
    const lookupField = node('div', undefined, 'form-field');
    const lookupLabel = node('label', 'Telegram ID или @username (из наблюдений бота)');
    lookupLabel.htmlFor = 'r122-ban-lookup-query';
    const lookupInput = node('input');
    lookupInput.id = 'r122-ban-lookup-query';
    lookupInput.maxLength = 64;
    lookupInput.required = true;
    lookupField.append(lookupLabel, lookupInput);
    const lookupBtn = node('button', 'Найти пользователя');
    lookupBtn.id = 'r122-ban-lookup-btn';
    lookupBtn.type = 'submit';
    const lookupResult = node('div');
    lookupResult.id = 'r122-ban-lookup-result';
    lookupForm.onsubmit = event => {
      event.preventDefault();
      void lookupBanTarget();
    };
    lookupForm.append(lookupField, lookupBtn, lookupResult);

    const filterRow = node('div', undefined, 'r114-toolbar');
    const searchField = node('div', undefined, 'form-field');
    const searchLabel = node('label', 'Фильтр списка по Telegram ID');
    searchLabel.htmlFor = 'r122-bans-search';
    const searchInput = node('input');
    searchInput.id = 'r122-bans-search';
    searchInput.inputMode = 'numeric';
    searchInput.maxLength = 20;
    searchField.append(searchLabel, searchInput);
    const reloadBtn = node('button', 'Обновить список');
    reloadBtn.id = 'r122-bans-reload';
    reloadBtn.type = 'button';
    reloadBtn.onclick = () => {
      bansCursor = null;
      void loadReportBans(false);
    };
    filterRow.append(searchField, reloadBtn);

    const list = node('div', undefined, 'r114-list');
    list.id = 'r122-bans-list';

    const moreBtn = node('button', 'Следующие записи');
    moreBtn.id = 'r122-bans-more';
    moreBtn.type = 'button';
    moreBtn.hidden = true;
    moreBtn.onclick = () => void loadReportBans(true);

    const confirmPanel = node('section', undefined, 'r114-preview-box');
    confirmPanel.id = 'r122-ban-confirm-panel';
    confirmPanel.hidden = true;
    const confirmTitle = node('h2', 'Подтверждение ограничения');
    confirmTitle.id = 'r122-ban-confirm-title';
    const confirmDetails = node('div');
    confirmDetails.id = 'r122-ban-confirm-details';
    const reasonField = node('div', undefined, 'form-field');
    const reasonLabel = node('label', 'Причина (обязательно)');
    reasonLabel.htmlFor = 'r122-ban-reason';
    const reasonInput = node('input');
    reasonInput.id = 'r122-ban-reason';
    reasonInput.maxLength = 200;
    reasonInput.required = true;
    reasonField.append(reasonLabel, reasonInput);
    const checkLabel = node('label');
    const checkInput = node('input');
    checkInput.type = 'checkbox';
    checkInput.id = 'r122-ban-confirm-check';
    checkLabel.append(checkInput, document.createTextNode(' Подтверждаю изменение ограничения только для scope: report_create'));
    const confirmBtns = node('div', undefined, 'actions');
    const confirmBtn = node('button', 'Подтвердить', 'primary');
    confirmBtn.id = 'r122-ban-confirm-btn';
    confirmBtn.type = 'button';
    confirmBtn.disabled = true;
    checkInput.onchange = () => {
      confirmBtn.disabled = !checkInput.checked || !banConfirmTarget;
    };
    confirmBtn.onclick = () => void submitBanChange();
    const cancelBtn = node('button', 'Отмена');
    cancelBtn.id = 'r122-ban-cancel-btn';
    cancelBtn.type = 'button';
    cancelBtn.onclick = () => resetBanConfirm();
    confirmBtns.append(confirmBtn, cancelBtn);
    confirmPanel.append(confirmTitle, confirmDetails, reasonField, checkLabel, confirmBtns);

    sec.replaceChildren(h1, lead, notice, status, lookupForm, filterRow, list, moreBtn, confirmPanel);
    return sec;
  }

  function renderBanRow(entry) {
    const card = node('article', undefined, 'card r114-item-card');
    card.dataset.userId = entry.user_id;
    card.append(node('h2', `Telegram ID: ${entry.telegram_id ?? 'н/д'} · ${entry.active ? 'Бан активен (report_create)' : 'Бан снят'}`));
    card.append(node('p', `User ID: ${entry.user_id} · Ревизия: ${entry.revision ?? '0'}`, 'muted'));
    if (entry.reason) card.append(node('p', `Причина: ${entry.reason}`));
    const actions = node('div', undefined, 'actions');
    const btn = node('button', entry.active ? 'Разбанить report_create' : 'Забанить report_create');
    btn.type = 'button';
    btn.dataset.action = entry.active ? 'unban-report' : 'ban-report';
    btn.dataset.userId = entry.user_id;
    btn.onclick = () => openBanConfirm({
      user_id: entry.user_id,
      telegram_id: entry.telegram_id,
      active: Boolean(entry.active),
      revision: String(entry.revision ?? '0'),
    });
    actions.append(btn);
    card.append(actions);
    return card;
  }

  async function loadReportBans(append = false) {
    ensureReportBansView();
    if (!host.isAuthenticated()) {
      setStatus('r122-bans-status', 'Войдите заново через Telegram.', true);
      return;
    }
    const seq = ++bansSeq;
    setStatus('r122-bans-status', 'Загрузка report-ban списка…');
    try {
      const qs = new URLSearchParams({ limit: '20' });
      const search = el('r122-bans-search')?.value.trim() ?? '';
      if (search) {
        if (!/^[1-9]\d{0,18}$/.test(search)) {
          setStatus('r122-bans-status', 'Для поиска в списке введите положительный числовой Telegram ID.', true);
          return;
        }
        qs.set('search', search);
      }
      if (append && bansCursor) qs.set('cursor', bansCursor);
      const data = await host.adminRequest('/api/v1/admin/report-bans?' + qs);
      if (seq !== bansSeq || !host.isAuthenticated() || host.getRoute() !== 'report-bans') return;

      const items = data.items ?? [];
      const list = el('r122-bans-list');
      if (!append) list.replaceChildren();
      if (!append && !items.length) {
        list.append(node('p', 'Записей report-ban пока нет.', 'muted'));
      } else {
        for (const item of items) list.append(renderBanRow(item));
      }
      bansCursor = data.next_cursor ?? null;
      el('r122-bans-more').hidden = !bansCursor;
      setStatus('r122-bans-status', 'Report-ban список загружен.');
      if (banConfirmTarget && !append) {
        openBanConfirm(banConfirmTarget);
      }
    } catch (error) {
      if (seq === bansSeq && host.isAuthenticated()) {
        setStatus('r122-bans-status', formatError(error), true);
      }
    }
  }

  async function lookupBanTarget() {
    const query = el('r122-ban-lookup-query').value.trim();
    const resBox = el('r122-ban-lookup-result');
    resBox.replaceChildren();
    if (!query) return;
    const seq = ++bansSeq;
    setStatus('r122-bans-status', 'Поиск пользователя в базе…');
    try {
      const numeric = /^[1-9]\d{0,18}$/.test(query);
      const result = await host.adminRequest('/api/v1/admin/roster/lookup?' + new URLSearchParams(numeric ? { telegram_id: query } : { username: query }));
      if (seq !== bansSeq || !host.isAuthenticated()) return;
      const profile = result?.profile ?? result;
      if (!profile || !profile.user_id) {
        setStatus('r122-bans-status', 'Пользователь не найден. Проверьте числовой Telegram ID.', true);
        return;
      }
      const chooseBtn = node('button', `Выбрать Telegram ID ${profile.telegram_id ?? query} (report_create)`);
      chooseBtn.type = 'button';
      chooseBtn.onclick = () => openBanConfirm({
        user_id: profile.user_id,
        telegram_id: profile.telegram_id ?? null,
        active: Boolean(profile.report_banned ?? false),
        revision: String(profile.report_ban_revision ?? '0'),
      });
      resBox.append(node('p', `Найден: User ID ${profile.user_id} · Telegram ID ${profile.telegram_id ?? 'н/д'}`, 'muted'), chooseBtn);
      setStatus('r122-bans-status', 'Пользователь найден. Подтвердите действие перед отправкой.');
    } catch (error) {
      if (seq === bansSeq && host.isAuthenticated()) {
        setStatus('r122-bans-status', formatError(error), true);
      }
    }
  }

  async function submitBanChange() {
    if (!banConfirmTarget || !el('r122-ban-confirm-check').checked) return;
    const reason = el('r122-ban-reason').value.trim();
    if (!reason) {
      setStatus('r122-bans-status', 'Укажите причину изменения report-ban.', true);
      return;
    }
    const action = banConfirmTarget.active ? 'unban' : 'ban';
    const payload = {
      expected_revision: String(banConfirmTarget.revision ?? '0'),
      reason,
    };
    banOp = opKey(banOp, { id: banConfirmTarget.user_id, action, ...payload });
    const currentOp = banOp;
    await runMutation(async () => {
      setStatus('r122-bans-status', 'Сохранение ограничения report_create…');
      try {
        await host.adminRequest(
          '/api/v1/admin/report-bans/' + encodeURIComponent(banConfirmTarget.user_id) + '/' + action,
          {
            method: 'POST',
            headers: { 'Idempotency-Key': currentOp.key },
            body: JSON.stringify(payload),
          },
        );
        if (!host.isAuthenticated()) return;
        banOp = null;
        resetBanConfirm();
        bansCursor = null;
        await loadReportBans(false);
        setStatus('r122-bans-status', action === 'ban' ? 'Ограничение report_create установлено.' : 'Ограничение report_create снято.');
      } catch (error) {
        if (host.isAuthenticated()) setStatus('r122-bans-status', formatError(error), true);
      }
    });
  }

  function reset() {
    inboxSeq++;
    cooldownSeq++;
    bansSeq++;
    inboxCursor = null;
    bansCursor = null;
    cooldownPolicy = null;
    resetTicketDetail();
    invalidateCooldownPreview();
    resetBanConfirm();
    if (el('r122-inbox-list')) el('r122-inbox-list').replaceChildren();
    if (el('r122-inbox-status-text')) el('r122-inbox-status-text').textContent = '';
    if (el('r122-cooldown-current')) el('r122-cooldown-current').replaceChildren();
    if (el('r122-cooldown-status')) el('r122-cooldown-status').textContent = '';
    if (el('r122-cooldown-reason')) el('r122-cooldown-reason').value = '';
    if (el('r122-bans-list')) el('r122-bans-list').replaceChildren();
    if (el('r122-bans-status')) el('r122-bans-status').textContent = '';
    if (el('r122-ban-lookup-result')) el('r122-ban-lookup-result').replaceChildren();
    if (el('r122-ban-lookup-query')) el('r122-ban-lookup-query').value = '';
  }

  window.R122SupportAdmin = {
    loadSettingsHub,
    loadInbox,
    loadCooldown,
    loadReportBans,
    reset,
  };
})();
