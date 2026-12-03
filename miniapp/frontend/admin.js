/* Independent admin entry point: never consumes the user's session or a URL credential. */
'use strict';
const adminTelegram = window.Telegram?.WebApp;
const element = id => document.getElementById(id);
const sessionStatus = element('admin-session-status');
const sessionKey = 'miniapp.admin.session';
let adminToken;
let adminActor;
let route = 'home';
let rosterKind;
let revision;
let readSequence = 0;
let pendingChange;
let mutationPending = false;
let confirmOpener;
let unknownChange;
let nextCursor;
let currentCursor;
const cursorHistory = [];
const resource = () => rosterKind === 'administrators' ? 'admins' : 'testers';
const isRevision = value => typeof value === 'string' && /^\d+$/.test(value);
const dialog = element('access-confirm');
const parents = {access:'home', administrators:'access', pilots:'access'};
function sessionFailure(message) {
  adminToken = undefined;
  adminActor = undefined;
  sessionStorage.removeItem(sessionKey);
  revision = undefined;
  element('access-review').disabled = true;
  element('policy-review').disabled = true;
  sessionStatus.textContent = message;
  sessionStatus.dataset.error = 'true';
  element('roster-list').replaceChildren();
  if (dialog.open && !mutationPending) dialog.close();
}
async function adminRequest(path, options = {}) {
  if (!adminToken && path !== '/api/v1/session') throw Error('Войдите заново через Telegram.');
  let response;
  try {
    response = await fetch(path, {...options, headers:{'Content-Type':'application/json','X-Contract-Version':'r1','X-Request-ID':crypto.randomUUID(), ...(adminToken ? {Authorization:'Bearer '+adminToken}:{}), ...options.headers}});
  } catch { throw Error('Нет связи с сервером. Проверьте подключение.'); }
  let body;
  try { body = await response.json(); } catch { throw Error('Сервер вернул неподдерживаемый ответ.'); }
  const accessDenied = response.status === 401 || (response.status === 403 && !['PROTECTED_OWNER','REPORT_BANNED'].includes(body.error?.code));
  if (accessDenied) sessionFailure('Доступ недоступен или отозван. Войдите заново через Telegram.');
  if (!response.ok) {
    const message = response.status === 409 ? 'Данные изменились или запись защищена. Обновите список и проверьте изменение заново.' : response.status === 429 ? 'Слишком много запросов. Повторите чтение позже.' : accessDenied ? sessionStatus.textContent : 'Операция не подтверждена сервером.';
    throw Object.assign(Error(message), {status:response.status});
  }
  return body.data ?? body;
}
function navigateAdmin(target) {
  if (!['home','access','administrators','pilots'].includes(target)) return;
  if (dialog.open || mutationPending) return;
  route = target;
  readSequence++;
  for (const id of ['home','access','roster']) element('admin-'+id).hidden = id !== (['administrators','pilots'].includes(target) ? 'roster' : target);
  element('admin-back').hidden = target === 'home';
  if (target === 'home') adminTelegram?.BackButton?.hide(); else adminTelegram?.BackButton?.show();
  document.querySelector('[data-route=home]').setAttribute('aria-current',target === 'home' ? 'page' : 'false');
  if (['administrators','pilots'].includes(target)) {
    rosterKind = target;
    element('policy-form').hidden = target !== 'pilots';
    element('policy-review').disabled = true;
    revision = undefined;
    pendingChange = undefined;
    element('roster-title').textContent = target === 'administrators' ? 'Администраторы' : 'Участники пилота';
    element('roster-search').value = '';
    currentCursor = undefined; cursorHistory.length = 0;
    resetAccessForm();
    element('access-review').disabled = true;
    void loadRoster();
  }
  const heading = document.querySelector('main > section:not([hidden]) h1');
  heading?.focus({preventScroll:true});
  window.scrollTo(0,0);
}
function adminBack() {
  // Native Back follows Escape: cancel a review, never submit or leave an in-flight command.
  if (mutationPending) return;
  if (dialog.open) { dialog.close(); return; }
  navigateAdmin(parents[route] ?? 'home');
}
for (const button of document.querySelectorAll('[data-route]')) button.onclick = () => navigateAdmin(button.dataset.route);
element('admin-back').onclick = adminBack;
adminTelegram?.BackButton?.onClick(adminBack);
async function loadRoster() {
  const sequence = ++readSequence;
  const kind = rosterKind;
  revision = undefined;
  element('access-review').disabled = true;
  element('policy-review').disabled = true;
  element('roster-status').textContent = 'Загрузка списка…';
  element('roster-list').setAttribute('aria-busy','true');
  element('roster-list').replaceChildren();
  try {
    const query = new URLSearchParams({limit:'20'});
    if (element('roster-search').value.trim()) query.set('search',element('roster-search').value.trim());
    if (currentCursor) query.set('cursor',currentCursor);
    const data = await adminRequest('/api/v1/admin/'+resource()+'?'+query);
    let listRevision = data.items?.[0]?.revision;
    if (kind === 'pilots') { const policy = await adminRequest('/api/v1/admin/admission-policy'); listRevision = policy.revision; element('policy-current').textContent = policy.mode === 'private' ? 'Закрытый пилот' : policy.mode === 'public' ? 'Публичный доступ' : 'Неизвестный режим'; element('policy-mode').value = policy.mode; element('policy-review').disabled = !['private','public'].includes(policy.mode); }
    else if (!listRevision) listRevision = (await adminRequest('/api/v1/admin/admins?limit=1')).items?.[0]?.revision;
    if (sequence !== readSequence || kind !== rosterKind) return;
    if (!isRevision(listRevision) || !Array.isArray(data.items)) throw Error('Неполные данные списка. Изменения недоступны.');
    revision = listRevision;
    nextCursor = data.next_cursor;
    element('roster-next').disabled = !nextCursor;
    element('roster-prev').disabled = !cursorHistory.length;
    for (const item of data.items) {
      const li = document.createElement('li');
      const id = document.createElement('code'); id.textContent = String(item.telegram_id);
      const label = document.createElement('p'); label.textContent = item.protected_owner ? 'Global_admin · защищённая запись' : !item.active ? 'Доступ отозван' : item.state === 'pending' ? 'Ожидает регистрации' : kind === 'administrators' ? 'Администратор' : 'Допущен к пилоту';
      li.append(id,label);
      if (item.active) {
        const revoke = document.createElement('button'); revoke.textContent = 'Отозвать доступ';
        const blocked = item.protected_owner;
        revoke.disabled = !!blocked;
        if (blocked) { const reason = document.createElement('p'); reason.className = 'muted'; reason.textContent = 'Global_admin защищён от отзыва.'; li.append(reason); }
        revoke.onclick = () => {
          element('access-id').value = String(item.telegram_id);
          element('access-id').readOnly = true;
          element('access-reason').focus();
          element('access-review').textContent = 'Проверить отзыв';
          // API06 keeps materialized UUID targets; API139 revokes pending
          // assignments by canonical Telegram ID without inventing a user.
          element('access-form').dataset.revokeByTelegram = String(kind === 'administrators' && !item.user_id);
          element('access-form').dataset.revokeTarget = kind === 'administrators' && item.user_id ? item.user_id : String(item.telegram_id);
          element('access-form').dataset.revokeRevision = item.revision;
          element('access-form').scrollIntoView({block:'center'});
        }; li.append(revoke);
      }
      element('roster-list').append(li);
    }
    element('roster-status').textContent = data.items.length ? 'Список загружен · версия '+revision : 'Записей по запросу нет.';
    element('access-review').disabled = false;
  } catch(error) {
    if (sequence === readSequence) element('roster-status').textContent = error.message;
  } finally {
    if (sequence === readSequence) element('roster-list').removeAttribute('aria-busy');
  }
}
element('roster-reload').onclick = () => void loadRoster();
element('roster-next').onclick = () => { if (!nextCursor) return; cursorHistory.push(currentCursor); currentCursor = nextCursor; void loadRoster(); };
element('roster-prev').onclick = () => { if (!cursorHistory.length) return; currentCursor = cursorHistory.pop(); void loadRoster(); };
let searchTimer;
element('roster-search').oninput = () => { clearTimeout(searchTimer); revision = undefined; element('access-review').disabled = true; currentCursor = undefined; cursorHistory.length = 0; searchTimer = setTimeout(() => void loadRoster(),300); };
element('access-form').onsubmit = event => {
  event.preventDefault();
  if (revision === undefined || mutationPending || !element('access-form').reportValidity()) return;
  const id = element('access-id').value.trim();
  if (!/^[1-9]\d{0,18}$/.test(id) || BigInt(id) > 4503599627370495n) {
    element('access-id').setCustomValidity('Введите положительный Telegram ID в поддерживаемых пределах Telegram.'); element('access-id').reportValidity(); return;
  }
  const reason = element('access-reason').value.trim();
  if (!reason) { element('access-reason').setCustomValidity('Укажите причину.'); element('access-reason').reportValidity(); return; }
  const revokeTarget = element('access-form').dataset.revokeTarget;
  const expected = revokeTarget ? element('access-form').dataset.revokeRevision : revision;
  const body = {expected_revision:expected,reason,...(revokeTarget ? {} : {telegram_id:id})};
  const telegramTarget = element('access-form').dataset.revokeByTelegram === 'true';
  const path = '/api/v1/admin/'+resource()+(revokeTarget ? (telegramTarget ? '/by-telegram-id/' : '/')+encodeURIComponent(revokeTarget)+'/revoke' : '');
  const fingerprint = JSON.stringify({path,body});
  pendingChange = {path,body,enabled:!revokeTarget,telegram_id:id,expected_revision:expected,reason,operation_id:unknownChange?.fingerprint === fingerprint ? unknownChange.operation_id : crypto.randomUUID(),fingerprint};
  element('confirm-summary').textContent = (pendingChange.enabled ? 'Предоставить' : 'Отозвать')+' доступ: '+id+' · '+(rosterKind === 'administrators' ? 'Администратор' : 'Участник пилота')+' · версия '+pendingChange.expected_revision+'. Причина: '+reason;
  element('roster-status').textContent = 'Новое изменение ожидает подтверждения. Команда ещё не отправлена.';
  element('confirm-status').textContent = '';
  element('confirm-submit').disabled = false;
  confirmOpener = element('access-review');
  dialog.showModal(); element('confirm-cancel').focus();
};
element('policy-form').onsubmit = event => {
  event.preventDefault();
  if (revision === undefined || !element('policy-form').reportValidity()) return;
  const reason = element('policy-reason').value.trim(); if (!reason) return;
  pendingChange = {path:'/api/v1/admin/admission-policy',method:'PUT',body:{mode:element('policy-mode').value,reason,expected_revision:revision},operation_id:crypto.randomUUID()};
  element('confirm-summary').textContent = 'Изменить режим допуска: '+(pendingChange.body.mode === 'private' ? 'Закрытый пилот — допуск по списку' : 'Публичный доступ — изменение допуска всех пользователей')+'. Версия '+revision+'. Причина: '+reason;
  element('roster-status').textContent = 'Новое изменение ожидает подтверждения. Команда ещё не отправлена.';
  element('confirm-status').textContent = ''; element('confirm-submit').disabled = false; confirmOpener = element('policy-review'); dialog.showModal(); element('confirm-cancel').focus();
};
function resetAccessForm() { element('access-form').reset(); element('access-id').readOnly = false; delete element('access-form').dataset.revokeTarget; delete element('access-form').dataset.revokeByTelegram; delete element('access-form').dataset.revokeRevision; element('access-review').textContent = 'Проверить предоставление'; }
element('access-reset').onclick = resetAccessForm;
for (const id of ['access-id','access-reason']) element(id).oninput = () => element(id).setCustomValidity('');
dialog.addEventListener('cancel',event => { if (mutationPending) event.preventDefault(); });
dialog.addEventListener('close',() => { pendingChange = undefined; confirmOpener?.focus(); });
element('confirm-cancel').onclick = () => { if (!mutationPending) dialog.close(); };
element('confirm-submit').onclick = async () => {
  if (!pendingChange || mutationPending) return;
  mutationPending = true;
  element('roster-status').textContent = 'Выполняется изменение…';
  element('confirm-submit').disabled = true;
  element('confirm-cancel').disabled = true;
  element('confirm-status').textContent = 'Сохранение…';
  dialog.setAttribute('aria-busy','true');
  try {
    const result = await adminRequest(pendingChange.path,{method:pendingChange.method ?? 'POST',headers:{'Idempotency-Key':pendingChange.operation_id},body:JSON.stringify(pendingChange.body)});
    if (!isRevision(result.revision)) throw Error('Подтверждение неполное. Проверьте актуальный список.');
    const selfRevoked = adminActor?.user_id && result.user_id === adminActor.user_id && result.active === false;
    unknownChange = undefined;
    dialog.close();
    if (selfRevoked) { sessionFailure('Ваш административный доступ отозван. Сессия очищена.'); return; }
    resetAccessForm();
    await loadRoster();
    element('roster-status').textContent = 'Изменение подтверждено сервером · версия '+result.revision+'. '+element('roster-status').textContent;
  } catch(error) {
    // Unknown outcomes are never replayed automatically. Reload before another review.
    unknownChange = pendingChange;
    pendingChange = undefined;
    revision = undefined;
    element('access-review').disabled = true;
    element('policy-review').disabled = true;
    element('roster-status').textContent = 'Изменение не подтверждено. Обновите список для сверки.';
    element('confirm-status').textContent = error.message+' Закройте окно и обновите список перед новым изменением.';
  } finally {
    mutationPending = false;
    element('confirm-cancel').disabled = false;
    dialog.removeAttribute('aria-busy');
  }
};
async function startAdmin() {
  adminTelegram?.ready();
  element('admin-session-retry').hidden = true;
  if (!adminTelegram?.initData) { sessionFailure('Откройте административное приложение из личного чата с ботом. Вход доступен только на административном домене.'); return; }
  const digest = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(adminTelegram.initData));
  const launch = Array.from(new Uint8Array(digest),b => b.toString(16).padStart(2,'0')).join('');
  let saved;
  try { saved = JSON.parse(sessionStorage.getItem(sessionKey)); } catch { sessionStorage.removeItem(sessionKey); }
  if (saved?.launch === launch) adminToken = saved.token;
  try {
    if (!adminToken) {
      const data = await adminRequest('/api/v1/session',{method:'POST',headers:{'X-Contract-Version':'r1'},body:JSON.stringify({launch_proof:adminTelegram.initData,requested_scope:'admin',origin:location.origin})});
      if (data.scope !== 'admin' || !data.token) throw Error('Административная сессия не подтверждена.');
      adminToken = data.token;
      sessionStorage.setItem(sessionKey,JSON.stringify({launch,token:adminToken}));
    }
    const identity = await adminRequest('/api/v1/session');
    if (identity.scope !== 'admin') throw Error('Неверная область сессии. Войдите заново.');
    adminActor = identity;
    sessionStatus.textContent = 'Подключено · административная сессия';
    sessionStatus.dataset.error = 'false';
  } catch(error) {
    sessionFailure(error.message);
    element('admin-session-retry').hidden = false;
  }
}
element('admin-session-retry').onclick = () => void startAdmin();
void startAdmin();
