/* Independent admin entry point: never consumes the user's session or a URL credential. */
'use strict';
const adminTelegram = window.Telegram?.WebApp;
const element = id => document.getElementById(id);
const sessionStatus = element('admin-session-status');
const sessionKey = 'miniapp.admin.session';
let adminToken;
let adminActor;
let sessionRevision = 0;
let statisticsSequence = 0;
let communicationsSequence = 0;
let broadcastSequence=0,broadcastDraft,broadcastPreview,broadcastSegments=[],broadcastMedia=[],broadcastButtons=[],broadcastEntities=[],broadcastUrls=[],broadcastCursor,broadcastOperation,broadcastLibraryCursor,broadcastResultId;
let providerSequence=0,providerCurrent,providerTemplates={},providerPreview,providerTested=false,providerDirty=false,providerCursor,providerHistoryCursor,providerRollback;
let pollSequence=0,pollSegments=[],pollDraft,pollPreview,pollCursor,pollSaveOperation,pollResultId;

let communicationSources;
let communicationPreview;
let communicationSaveOperation;
let legalSequence=0,legalCurrent,legalPreview,legalSource,legalDraft,adminConsent;
let adminLaunch;
let adminSignedOut = false;
let logoutPending = false;
const logoutButton = element('admin-logout');
const logoutMessage = 'Вы вышли. Закройте окно и откройте «Админ панель» кнопкой в боте Telegram.';
logoutButton.onclick = async () => {
  if (!adminToken || adminSignedOut || logoutPending || mutationPending) return;
  logoutPending = true;
  logoutButton.disabled = true;
  sessionStatus.textContent = 'Выполняется выход…';
  element('admin-session-retry').hidden = true;
  try {
    const result = await adminRequest('/api/v1/session', {method:'DELETE'});
    if (!(result instanceof Response) || result.status !== 204) throw Error('Неожиданный ответ сервера.');
    sessionStorage.setItem('miniapp.admin.logout', adminLaunch);
    adminSignedOut = true;
    sessionFailure(logoutMessage);
    sessionStatus.dataset.error = 'false';
  } catch (error) {
    if (adminToken) {
      sessionStatus.textContent = 'Выход не подтверждён сервером. ' + error.message;
      sessionStatus.dataset.error = 'true';
    }
  } finally {
    logoutPending = false;
    logoutButton.disabled = !adminToken;
  }
};
let route = 'home';
let rosterKind;
let revision;
let lookupSequence = 0;
let selectedProfile;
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
const parents = {providers:'provider-settings',studios:'provider-settings',models:'provider-settings',routes:'provider-settings',tariffs:'provider-settings',referrals:'provider-settings','provider-settings':'home',gateways:'finance',presets:'finance','manual-credit':'finance',finance:'home',broadcasts:'communications',polls:'communications',settings:'home',legal:'settings','support-inbox':'settings','support-cooldown':'settings','report-bans':'settings',notifications:'settings','notification-deliveries':'notifications',communications:'home', statistics:'home', access:'home', administrators:'access', pilots:'access'};
function sessionFailure(message) {
  window.__r114Routing?.reset?.();
  window.R115Tariffs?.reset?.();
  window.R118ReferralsAdmin?.reset?.();
  window.R119Gateways?.reset?.();
  window.R120ManualCredit?.reset?.();
  window.R122SupportAdmin?.reset?.();
  window.R123Notifications?.reset?.();
  resetProviders();
  resetBroadcasts();
  resetPolls();
  legalSequence++;legalCurrent=legalPreview=legalSource=legalDraft=adminConsent=undefined;
  for(const id of ['legal-current','legal-history','legal-preview-content','admin-consent-docs'])element(id)?.replaceChildren();
  for(const id of ['legal-markdown','legal-reason'])if(element(id))element(id).value='';
  for(const id of ['legal-diff','legal-export-content'])if(element(id))element(id).textContent='';
  if(element('admin-consent'))element('admin-consent').hidden=true;
  if(element('legal-review'))element('legal-review').hidden=true;
  if(element('legal-preview'))element('legal-preview').disabled=true;
  sessionRevision++;
  statisticsSequence++;
  communicationsSequence++; communicationPreview=undefined; communicationSaveOperation=undefined; communicationSources=undefined;
  for(const id of ['comm-name','comm-poll-id','comm-poll-options'])if(element(id))element(id).value='';
  for(const id of ['comm-all','comm-paid','comm-new','comm-active'])if(element(id))element(id).checked=false;
  for(const id of ['comm-preview-button','comm-refresh'])if(element(id))element(id).disabled=true;
  for(const id of ['comm-preview','comm-segments','comm-campaigns','comm-detail','comm-poll-catalog']) element(id)?.replaceChildren();
  if(element('comm-status'))element('comm-status').textContent='';
  element('stats-results')?.replaceChildren();
  if (element('stats-status')) element('stats-status').textContent = '';
  pendingChange = undefined; unknownChange = undefined;
  nextCursor = currentCursor = undefined; cursorHistory.length = 0;
  for (const id of ['profile-status', 'confirm-summary', 'confirm-status', 'policy-current', 'roster-status']) element(id).textContent = '';
  for (const id of ['profile-query', 'roster-search', 'access-id', 'access-reason', 'policy-reason']) element(id).value = '';
  resetAccessForm();
  element('roster-prev').disabled = element('roster-next').disabled = element('confirm-submit').disabled = true;
  lookupSequence++; readSequence++; selectedProfile = undefined;
  element('profile-result').replaceChildren();
  adminToken = undefined;
  logoutButton.hidden = true;
  adminActor = undefined;
  sessionStorage.removeItem(sessionKey);
  revision = undefined;
  element('access-review').disabled = true;
  element('policy-review').disabled = true;
  element('profile-find').disabled = true;
  sessionStatus.textContent = message;
  sessionStatus.dataset.error = 'true';
  element('roster-list').replaceChildren();
  if (dialog.open && !mutationPending) dialog.close();
}
async function adminRequest(path, options = {}) {
  if (adminSignedOut || (!adminToken && path !== '/api/v1/session')) throw Error('Войдите заново через Telegram.');
  const session = sessionRevision;
  const current = () => { if (session !== sessionRevision) throw Error('Войдите заново через Telegram.'); };
  let response;
  try {
    response = await fetch(path, {...options, headers:{'Content-Type':'application/json','X-Contract-Version':'r1','X-Request-ID':crypto.randomUUID(), ...(adminToken ? {Authorization:'Bearer '+adminToken}:{}), ...options.headers}});
  } catch { throw Error('Нет связи с сервером. Проверьте подключение.'); }
  if (response.status === 204) {
    // The logout receipt is conclusive even if another read already denied access.
    if (path !== '/api/v1/session' || options.method !== 'DELETE') current();
    return response;
  }
  const raw = await response.text();
  current();
  let body;
  try { body = JSON.parse(raw); } catch {
    if (['PROTECTED_OWNER', 'REPORT_BANNED'].includes(raw.trim())) body = {error:{code:raw.trim()}};
    else if (response.status === 401 || response.status === 403) {
      sessionFailure('Доступ недоступен или отозван. Войдите заново через Telegram.');
      throw Object.assign(Error(sessionStatus.textContent), {status:response.status});
    } else throw Error('Сервер вернул неподдерживаемый ответ.');
  }
  if(response.status===428||(response.status===409&&['LEGAL_VERSION_STALE','LEGAL_VERSION_CHANGED'].includes(body?.error?.code))){
    let docs=body?.data??body;
    if(!docs?.documents){const res=await fetch('/api/v1/legal');if(!res.ok)throw Error('Актуальные документы недоступны.');const value=await res.json();docs=value.data??value;}
    offerAdminConsent(docs);throw Object.assign(Error('Подтвердите актуальное согласие.'),{status:428,documents:docs});
  }
  const accessDenied = response.status === 401 || (response.status === 403 && !['PROTECTED_OWNER','REPORT_BANNED','TEST_TARGET_DENIED','MANUAL_CREDIT_DISABLED','FEATURE_DISABLED'].includes(body?.error?.code));
  if (accessDenied) sessionFailure('Доступ недоступен или отозван. Войдите заново через Telegram.');
  if (!response.ok) {
    const message = response.status === 409 ? 'Данные изменились или запись защищена. Обновите список и проверьте изменение заново.' : response.status === 429 ? 'Слишком много запросов. Повторите чтение позже.' : accessDenied ? sessionStatus.textContent : 'Операция не подтверждена сервером.';
    throw Object.assign(Error(message), {status:response.status,code:body?.error?.code});
  }
  return body?.data ?? body;
}
function navigateAdmin(target) {
  if(adminConsent)return;
  if (!['home','access','administrators','pilots','statistics','communications','settings','legal','support-inbox','support-cooldown','report-bans','notifications','notification-deliveries','polls','broadcasts','provider-settings','providers','studios','models','routes','tariffs','referrals','finance','gateways','presets','manual-credit'].includes(target)) return;
  if (dialog.open || mutationPending) return;
  lookupSequence++; selectedProfile = undefined;
  element('profile-result').replaceChildren(); element('profile-status').textContent = '';
  route = target;
  readSequence++;
  for (const id of ['home','access','roster','statistics','communications','settings','legal','support-inbox','support-cooldown','report-bans','notifications','notification-deliveries','polls','broadcasts','provider-settings','providers','studios','models','routes','tariffs','referrals','finance','gateways','presets','manual-credit']) element('admin-'+id).hidden = id !== (['administrators','pilots'].includes(target) ? 'roster' : target);
  if(element('admin-consent')&&!adminConsent)element('admin-consent').hidden=true;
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
  if (target === 'statistics') void loadStatistics();
  if (target === 'communications') void loadCommunications();
  if (target === 'legal') void loadLegal();
  if (target === 'polls') void loadPolls();
  if (target === 'broadcasts') void loadBroadcasts();
  if (target === 'providers') void loadProviders();
  if (['studios','models','routes'].includes(target)) window.__r114Routing?.load?.(target);
  if (target === 'tariffs') window.R115Tariffs?.load?.();
  if (target === 'referrals') window.R118ReferralsAdmin?.openReferrals?.();
  if (target === 'finance') window.R119Gateways?.loadFinance?.();
  if (target === 'gateways') window.R119Gateways?.loadGateways?.();
  if (target === 'presets') window.R119Gateways?.loadPresets?.();
  if (target === 'manual-credit') window.R120ManualCredit?.openManualCredit?.();
  if (target === 'settings') window.R122SupportAdmin?.loadSettingsHub?.();
  if (target === 'support-inbox') window.R122SupportAdmin?.loadInbox?.();
  if (target === 'support-cooldown') window.R122SupportAdmin?.loadCooldown?.();
  if (target === 'report-bans') window.R122SupportAdmin?.loadReportBans?.();
  if (target === 'notifications') window.R123Notifications?.loadRoutes?.();
  if (target === 'notification-deliveries') window.R123Notifications?.loadDeliveries?.();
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
      const presentation = document.createElement('p');
      presentation.textContent = 'Сведения профиля и назначения загружаются…';
      li.append(presentation);
      const history = document.createElement('details');
      const summary = document.createElement('summary'); summary.textContent = 'История доступа';
      const historyStatus = document.createElement('p'); historyStatus.setAttribute('role','status');
      const events = document.createElement('ol');
      const more = document.createElement('button'); more.textContent = 'Следующая страница истории'; more.hidden = true;
      const source = document.createElement('select'); source.setAttribute('aria-label','Источник истории');
      const membershipSource = document.createElement('option'); membershipSource.value = 'membership'; membershipSource.textContent = 'Изменения состава R1'; source.append(membershipSource);
      if (kind === 'administrators') { const legacy = document.createElement('option'); legacy.value = 'legacy'; legacy.textContent = 'Существующая история ролей (включая bootstrap)'; source.append(legacy); }
      history.append(summary,source,historyStatus,events,more); li.append(history);
      let historyCursor, historyLoaded = false, historyBusy = false;
      const current = () => sequence === readSequence && kind === rosterKind && !!adminToken;
      const base = '/api/v1/admin/roster/member?'+new URLSearchParams({domain:kind === 'administrators' ? 'admins' : 'testers',telegram_id:String(item.telegram_id)});
      void adminRequest(base+'&limit=1').then(detail => {
        if (!current()) return;
        if (!detail || typeof detail.added_at !== 'string') throw Error('Сведения профиля не подтверждены сервером.');
        const by = detail.added_by;
        presentation.textContent = profileText(detail.profile)+' · Назначен: '+detail.added_at+' · Кем: '+
          (by ? profileText(by.profile)+' · '+(by.telegram_id ?? by.user_id) : 'неизвестно (источник не содержит actor)');
      }).catch(error => { if (current()) presentation.textContent = 'Сведения недоступны: '+error.message; });
      const loadHistory = async () => {
        if (historyBusy || !current()) return;
        const requestedSource = source.value, requestedCursor = historyCursor;
        historyBusy = true; more.disabled = true; historyStatus.textContent = 'Загрузка истории…'; events.replaceChildren();
        try {
          const detail = await adminRequest(base+'&history_source='+source.value+'&limit=20'+(historyCursor ? '&before_revision='+encodeURIComponent(historyCursor) : ''));
          if (!current() || source.value !== requestedSource || historyCursor !== requestedCursor) return;
          for (const event of detail.history) {
            const row = document.createElement('li');
            row.textContent = event.occurred_at+' · actor '+(event.actor_user_id ?? 'неизвестен')+' · '+
              (event.source_namespace === 'http_admin_role_events' ? (event.before_role ?? 'предыдущая роль неизвестна') : event.before_active === null ? 'предыдущее состояние неизвестно' : event.before_active ? 'доступ был активен' : 'доступ был отозван')+' → '+
              (event.source_namespace === 'http_admin_role_events' ? (event.after_role ?? 'без роли') : event.after_active ? 'доступ предоставлен' : 'доступ отозван')+' · '+event.reason+' · Источник: '+event.source_namespace+' / '+event.source_id;
            events.append(row);
          }
          historyCursor = detail.next_before_revision; more.hidden = !historyCursor;
          historyLoaded = true; historyStatus.textContent = detail.history.length ? 'История загружена.' : 'В источнике нет событий для этой записи.';
        } catch(error) { if (current()) { historyStatus.textContent = error.message; historyLoaded = false; } }
        finally { historyBusy = false; more.disabled = false; if (current() && source.value !== requestedSource) void loadHistory(); }
      };
      history.ontoggle = () => { if (history.open && !historyLoaded) void loadHistory(); };
      more.onclick = () => void loadHistory();
      source.onchange = () => { historyCursor = undefined; historyLoaded = false; void loadHistory(); };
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
function profileText(profile) {
  if (!profile) return 'Профиль неизвестен';
  const name = [profile.first_name,profile.last_name].filter(Boolean).join(' ');
  return [name,profile.username ? '@'+profile.username : '',profile.observed_at ? 'наблюдение '+profile.observed_at : 'имя не сохранено'].filter(Boolean).join(' · ');
}
element('profile-query').oninput = () => { lookupSequence++; element('profile-result').replaceChildren(); element('profile-status').textContent = ''; };
element('profile-lookup').onsubmit = async event => {
  event.preventDefault();
  const query = element('profile-query').value.trim();
  if (!query || mutationPending) return;
  const sequence = ++lookupSequence, kind = rosterKind;
  element('profile-result').replaceChildren(); element('profile-status').textContent = 'Поиск в базе…';
  const numeric = /^[1-9]\d{0,18}$/.test(query);
  try {
    const result = await adminRequest('/api/v1/admin/roster/lookup?'+new URLSearchParams(numeric ? {telegram_id:query} : {username:query}));
    if (sequence !== lookupSequence || kind !== rosterKind || !adminToken) return;
    if (!result.profile) { element('profile-status').textContent = 'Профиль не найден в сохранённых наблюдениях. Введите подтверждённый числовой ID вручную.'; return; }
    const profile = result.profile;
    element('profile-status').textContent = 'Найден Telegram ID: '+profile.telegram_id+' · '+profileText(profile);
    const choose = document.createElement('button'); choose.type = 'button';
    choose.textContent = 'Подтверждаю выбор ID '+profile.telegram_id;
    choose.onclick = () => {
      if (sequence !== lookupSequence || kind !== rosterKind || mutationPending) return;
      resetAccessForm(); selectedProfile = profile;
      element('access-id').value = profile.telegram_id; element('access-id').readOnly = true;
      element('access-reason').focus();
      element('profile-status').textContent = 'Выбран ID '+profile.telegram_id+'. Изменение ещё не отправлено: укажите причину и проверьте подтверждение.';
    };
    element('profile-result').append(choose);
  } catch(error) {
    if (sequence === lookupSequence) element('profile-status').textContent = error.code === 'AMBIGUOUS_USERNAME' ? 'Username неоднозначен в базе. Используйте подтверждённый числовой ID.' : error.message;
  }
};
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
  element('confirm-summary').textContent = (pendingChange.enabled ? 'Предоставить' : 'Отозвать')+' доступ: '+id+' · '+(rosterKind === 'administrators' ? 'Администратор' : 'Участник пилота')+' · версия '+pendingChange.expected_revision+'. Причина: '+reason+(selectedProfile?.telegram_id === id ? ' · Найденный профиль: '+profileText(selectedProfile) : '');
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
function resetAccessForm() { selectedProfile = undefined; element('access-form').reset(); element('access-id').readOnly = false; delete element('access-form').dataset.revokeTarget; delete element('access-form').dataset.revokeByTelegram; delete element('access-form').dataset.revokeRevision; element('access-review').textContent = 'Проверить предоставление'; }
element('access-reset').onclick = resetAccessForm;
for (const id of ['access-id','access-reason']) element(id).oninput = () => { element(id).setCustomValidity(''); if (id === 'access-id') selectedProfile = undefined; };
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
    unknownChange = adminToken ? pendingChange : undefined;
    pendingChange = undefined;
    revision = undefined;
    element('access-review').disabled = true;
    element('policy-review').disabled = true;
    element('roster-status').textContent = 'Изменение не подтверждено. Обновите список для сверки.';
    element('confirm-status').textContent = error.message+' Закройте окно и обновите список перед новым изменением.';
    if (!adminToken && dialog.open) dialog.close();
  } finally {
    mutationPending = false;
    element('confirm-cancel').disabled = false;
    dialog.removeAttribute('aria-busy');
  }
};
async function startAdmin(documents) {
  if (adminSignedOut || logoutPending) return;
  adminTelegram?.ready();
  element('admin-session-retry').hidden = true;
  if (!adminTelegram?.initData) { sessionFailure('Откройте «Админ панель» кнопкой в сообщении бота Telegram. Вход доступен только на административном домене.'); return; }
  const digest = await crypto.subtle.digest('SHA-256',new TextEncoder().encode(adminTelegram.initData));
  const launch = Array.from(new Uint8Array(digest),b => b.toString(16).padStart(2,'0')).join('');
  adminLaunch = launch;
  if (sessionStorage.getItem('miniapp.admin.logout') === launch) {
    adminSignedOut = true;
    sessionFailure(logoutMessage);
    sessionStatus.dataset.error = 'false';
    return;
  }
  sessionStorage.removeItem('miniapp.admin.logout');
  let saved;
  try { saved = JSON.parse(sessionStorage.getItem(sessionKey)); } catch { sessionStorage.removeItem(sessionKey); }
  if (saved?.launch === launch) adminToken = saved.token;
  try {
    if (!adminToken) {
      const data = await adminRequest('/api/v1/session',{method:'POST',headers:{'X-Contract-Version':'r1'},body:JSON.stringify({launch_proof:adminTelegram.initData,requested_scope:'admin',origin:location.origin,...(documents ? {documents:documents.documents.map(({kind,version_id,hash})=>({kind,version_id,hash}))}: {})})});
      if (data.scope !== 'admin' || !data.token) { sessionFailure('Административная сессия не подтверждена.'); throw Error(sessionStatus.textContent); }
      adminToken = data.token;
      sessionStorage.setItem(sessionKey,JSON.stringify({launch,token:adminToken}));
    }
    const identity = await adminRequest('/api/v1/session');
    if (identity.scope !== 'admin') { sessionFailure('Неверная область сессии. Войдите заново.'); throw Error(sessionStatus.textContent); }
    if (!adminToken) throw Error('Войдите заново через Telegram.');
    adminActor = identity;
    adminConsent=undefined;element('admin-consent').hidden=true;
    element('profile-find').disabled = false;
    element('comm-preview-button').disabled=false; element('comm-refresh').disabled=false;
    sessionStatus.textContent = 'Подключено · административная сессия';
    logoutButton.hidden = false;
    logoutButton.disabled = false;
    sessionStatus.dataset.error = 'false';
  } catch(error) {
    // A late startup read cannot overwrite confirmed logout or replay its proof.
    if (adminSignedOut) return;
    // Transport/503/validation errors do not establish a server-side revoke.
    sessionStatus.textContent = error.message;
    sessionStatus.dataset.error = 'true';
    element('admin-session-retry').hidden = false;
  }
}
element('admin-session-retry').onclick = () => void startAdmin();
void startAdmin();

// Aggregate-only dashboard. No polling, auth material, HTML interpolation or mutations.
const statsLabels = {audience_total:'Общая аудитория',consent_current:'Согласие принято',new_users:'Новые пользователи',active_users:'Активные · все каналы',dau:'DAU · сегодня UTC',active_bot:'Telegram-бот',active_app:'Mini App',event_count:'Значимые события',paying_users:'Оплатившие · real'};
function statsNode(tag,text,className) {
  const node=document.createElement(tag); if (text!==undefined) node.textContent=text;
  if(className) node.className=className; return node;
}
function statsTable(title,headers,rows) {
  const section=statsNode('section',undefined,'card'); section.append(statsNode('h2',title));
  if(!rows.length) { section.append(statsNode('p','За выбранный период записей нет.','muted')); return section; }
  const scroll=statsNode('div',undefined,'stats-table-scroll'), table=statsNode('table');
  const head=statsNode('tr'); for(const name of headers) head.append(statsNode('th',name));
  const thead=statsNode('thead'); thead.append(head); table.append(thead);
  const body=statsNode('tbody'); for(const row of rows) {const tr=statsNode('tr'); for(const value of row) tr.append(statsNode('td',value??'н/д')); body.append(tr);}
  table.append(body); scroll.append(table); section.append(scroll); return section;
}
function statsChart(series) {
  const section=statsNode('section',undefined,'card'); section.append(statsNode('h2','Активность по каналам'));
  section.append(statsNode('p','Telegram · синий   Mini App · розовый   Все каналы · зелёный. Уникальные пользователи в каждом интервале. Неполные интервалы отмечены *; до начала учёта — н/д.','muted'));
  const ns='http://www.w3.org/2000/svg', svg=document.createElementNS(ns,'svg');
  svg.setAttribute('viewBox','0 0 640 220');svg.setAttribute('role','img');svg.setAttribute('aria-label','График активности Telegram, Mini App и всех каналов');svg.classList.add('stats-chart');
  let maximum=1;for(const point of series) for(const value of Object.values(point.observed)) maximum=Math.max(maximum,Number(value));
  for(const [key,color] of [['active_bot','#7caaff'],['active_app','#f49ac2'],['active_users','#6dd6b6']]) {
    let segment=[];const flush=()=>{if(!segment.length)return;const path=document.createElementNS(ns,'polyline');path.setAttribute('points',segment.join(' '));path.setAttribute('fill','none');path.setAttribute('stroke',color);path.setAttribute('stroke-width','3');svg.append(path);segment=[];};
    series.forEach((point,index)=>{const value=point.values[key] ?? (point.partial?point.observed[key]:null);if(value===null){flush();return;}const x=20+index*600/Math.max(1,series.length-1),y=195-Number(value)/maximum*175;segment.push(x+','+y);const dot=document.createElementNS(ns,'circle');dot.setAttribute('cx',x);dot.setAttribute('cy',y);dot.setAttribute('r','3');dot.setAttribute('fill',color);svg.append(dot);});flush();
  }
  section.append(svg,statsNode('p','Шкала: 0 — '+maximum+' пользователей на интервал.','muted'));
  const detail=statsNode('details');detail.append(statsNode('summary','Точные значения графика'));
  detail.append(statsTable('Интервалы UTC',['Начало','Telegram','Mini App','Все каналы'],series.map(p=>[p.at+(p.partial?' *':''),...['active_bot','active_app','active_users'].map(k=>p.values[k]??(p.partial?'набл. '+p.observed[k]:'н/д'))])));section.append(detail);return section;
}
async function loadStatistics() {
  const sequence=++statisticsSequence, status=element('stats-status'), results=element('stats-results');
  results.replaceChildren();status.textContent='Загрузка показателей…';status.dataset.error='false';
  if(!adminToken){status.textContent='Откройте административную панель заново через Telegram.';return;}
  try {
    const data=await adminRequest('/api/v1/admin/statistics?'+new URLSearchParams({period:element('stats-period').value,timezone:'UTC'}));
    if(sequence!==statisticsSequence||route!=='statistics'||!adminToken)return;
    if(!Array.isArray(data.values)||!Array.isArray(data.series)||!data.financial)throw Error('Неполный ответ статистики.');
    const grid=statsNode('div',undefined,'stats-grid');
    for(const metric of data.values){const card=statsNode('article',undefined,'card stats-metric');card.append(statsNode('h2',statsLabels[metric.metric]??metric.metric));card.append(statsNode('strong',metric.value??'н/д','stats-value'));
      if(metric.value===null&&metric.observed!==null)card.append(statsNode('p','Наблюдалось: '+metric.observed+' · неполный период','muted'));
      card.append(statsNode('p','Предыдущий: '+(metric.previous??'н/д')+' · изменение: '+(metric.delta_percent===null?'н/д':metric.delta_percent+'%'),'muted'));grid.append(card);}
    results.append(grid,statsChart(data.series));
    results.append(statsNode('p','Учёт активности с '+data.coverage_start+'. График: '+data.series_from+' — '+data.series_to+'. История до начала учёта неизвестна.','notice'));
    const finance=data.financial; results.append(statsNode('p','Валюты не складываются. Платежи с неизвестным происхождением не считаются подтверждёнными real. Возвраты показаны накопительно по платежам периода; спорные суммы — н/д.','notice'));
    if(finance.payment_groups_truncated||finance.funding_groups_truncated)results.append(statsNode('p','Финансовая детализация недоступна: превышен предел групп. Итоги не подменены частичными.','notice'));
    results.append(statsTable('Платежи · валюты раздельно',['Происхождение / статус','Провайдер','Валюта','Записей','Пользователей','Сумма','Возврат','Нетто','Единица'],finance.payment_groups.map(r=>[r.classification,r.provider,r.currency,r.payment_count,r.paying_users,r.amount,r.refund_amount,r.net_amount,r.unit])));
    results.append(statsTable('Начисления · не выручка',['Вид','Режим','Сумма','Единица'],finance.funding_groups.map(r=>[r.kind,r.mode,r.amount,r.unit])));
    if(data.jobs) {
      results.append(statsNode('p',data.jobs.note,'notice'));
      results.append(statsTable('Задания · разрезы',['Провайдер','Модель','Тип','Статус','Режим','Количество'],data.jobs.groups.map(r=>[r.provider,r.model_id,r.category,r.status,r.mode,r.count])));
    }
    const definitions=statsNode('details');definitions.append(statsNode('summary','Определения и ограничения'));for(const text of Object.values(data.definitions))definitions.append(statsNode('p',text,'muted'));results.append(definitions);
    status.textContent='Срез '+data.as_of+' · '+data.timezone+' · ['+data.from+', '+data.to+')';
  } catch(error) {if(sequence!==statisticsSequence||!adminToken)return;results.replaceChildren();status.textContent='Статистика недоступна. '+error.message;status.dataset.error='true';}
}
if(element('stats-reload')) element('stats-reload').onclick=()=>void loadStatistics();
if(element('stats-period')) element('stats-period').onchange=()=>void loadStatistics();

// R1-09: finite predicates, explicit preview, no transport activation or polling.
function communicationError(error){if(adminToken)element('comm-status').textContent=error.status===503?'Источник данных недоступен. История не заменена нулём.':error.status===409?'Сегмент или аудитория изменились. Получите новый preview.':error.message;}
function communicationFilters(predicate){const labels={all_eligible:'Все доступные',paid_topup:'Подтверждённое реальное пополнение',registered_between:'Дата создания профиля',active_between:'Значимая активность',poll_answer:'Ответ в известном опросе',poll_nonresponse:'Не ответил среди получивших опрос',last_delivery:'Результат предыдущей доставки',consent_current:'Согласие',admitted:'Допуск'};return predicate.combine+': '+predicate.clauses.map(c=>(labels[c.type]??c.type)+(c.from?' ['+c.from+', '+c.to+')':'')+(c.poll_id?' · '+c.poll_id:'')+(c.option_ids?.length?' · варианты '+c.option_ids.join(', '):'')).join('; ');}
async function loadCommunications(){
 const sequence=++communicationsSequence;element('comm-status').textContent='Загрузка…';
 for(const id of ['comm-segments','comm-campaigns','comm-detail'])element(id).replaceChildren();
 if(!adminToken){element('comm-status').textContent='Войдите заново через Telegram.';return;}
 try{
  const [sources,segments,campaigns]=await Promise.all([adminRequest('/api/v1/admin/segments/sources'),adminRequest('/api/v1/admin/segments?limit=20'),adminRequest('/api/v1/admin/communication-tests?limit=20')]);
  if(sequence!==communicationsSequence||!adminToken||route!=='communications')return;
  communicationSources=sources;element('comm-poll-fields').disabled=!sources.poll_source_available;
  renderPollChoices(sources.polls??[]);
  element('comm-poll-source').textContent=sources.poll_source_available?'Только известные неанонимные опросы с сохранённой картой вариантов.':'Источник будущих опросов недоступен. Ответы не имитируются.';
  element('comm-notice').textContent='Версия существующего согласия: '+sources.consent_version+'. '+sources.notice;
  if(!segments.items.length)element('comm-segments').append(statsNode('p','Сохранённых сегментов пока нет.','muted'));
  for(const segment of segments.items){const button=statsNode('button',segment.name+' · ревизия '+segment.revision);button.type='button';button.onclick=()=>void previewSavedSegment(segment);element('comm-segments').append(button);}
  if(segments.next_cursor)element('comm-segments').append(statsNode('p','Показаны первые20 сохранённых сегментов.','muted'));
  if(!campaigns.items.length)element('comm-campaigns').append(statsNode('p','Подготовленных тестовых очередей пока нет.','muted'));
  for(const campaign of campaigns.items){const button=statsNode('button','Тест '+campaign.id.slice(0,8)+' · '+campaign.state+' · получателей '+campaign.recipient_count);button.type='button';button.onclick=()=>void showCommunication(campaign.id);element('comm-campaigns').append(button);}
  element('comm-status').textContent='Данные загружены. Реальная доставка не включена.';
 }catch(error){if(sequence===communicationsSequence)communicationError(error);}
}
async function previewSavedSegment(segment){
 communicationPreview=undefined;element('comm-preview').replaceChildren();
 const sequence=++communicationsSequence;
 try{const data=await adminRequest('/api/v1/admin/segments/preview',{method:'POST',body:JSON.stringify({id:segment.id,expected_revision:segment.revision})});if(sequence!==communicationsSequence||!adminToken)return;communicationPreview=data;
  const card=statsNode('section',undefined,'card');card.append(statsNode('h2','Предпросмотр аудитории'),statsNode('p',communicationFilters(data.predicate)),statsNode('p','Ревизия: '+data.revision+' · уникальных получателей: '+data.unique_count),statsNode('p','Срез: '+data.as_of+' · действует до '+data.expires_at,'muted'));
  if(data.unique_count==='0')card.append(statsNode('p','Пустая аудитория. Сообщения отправлены не будут.','notice'));
  const names={no_consent:'Нет согласия',no_admission:'Нет допуска / заблокирован',unreachable:'Нет доступного личного чата',opted_out:'Отказ от коммуникаций',not_matching:'Не соответствуют фильтрам'};
  for(const exclusion of data.exclusions)card.append(statsNode('p',(names[exclusion.reason]??exclusion.reason)+': '+exclusion.count,'muted'));
  const queue=statsNode('button','Подготовить изолированную тестовую очередь');queue.type='button';queue.onclick=async()=>{queue.disabled=true;try{const result=await adminRequest('/api/v1/admin/communication-tests',{method:'POST',body:JSON.stringify({preview_id:data.preview_id,fingerprint:data.fingerprint})});if(sequence!==communicationsSequence||!adminToken)return;renderCommunication(result);element('comm-status').textContent='Тестовая очередь сохранена. Отправка Telegram отключена.';}catch(error){communicationError(error);}finally{queue.disabled=false;}};card.append(queue);element('comm-preview').append(card);element('comm-status').textContent='Preview сохранён. Количество соответствует зафиксированному множеству.';
 }catch(error){if(sequence===communicationsSequence)communicationError(error);}
}
function renderCommunication(data){
 const card=statsNode('section',undefined,'card');card.append(statsNode('h2','Тестовая очередь '+data.id.slice(0,8)),statsNode('p','Ревизия сегмента: '+data.segment_revision+' · получателей: '+data.recipient_count),statsNode('p','Состояние: '+data.state),statsNode('p','Срез: '+(data.as_of??'н/д'),'muted'),statsNode('p',data.definitions,'notice'));
 const names={pending:'Ожидает',claimed:'Обрабатывается',sending:'Передаётся тестовому транспорту',sent:'Принято тестовым транспортом',error:'Ошибка',unavailable:'Недоступен',opted_out:'Исключён: согласие / opt-out',suppressed:'Исключён: допуск',unknown:'Результат неизвестен',stopped:'Остановлено'};
 for(const [key,label]of Object.entries(names))card.append(statsNode('p',label+': '+(data.counts[key]??'0')));
 card.append(statsNode('p','Принято Telegram: н/д · прочтение: н/д','notice'),statsNode('p','Клики: '+(data.clicks.total??'н/д')+' · уникальных: '+(data.clicks.unique??'н/д')+' · CTR: '+(data.clicks.ctr_percent===null?'н/д':data.clicks.ctr_percent+'%')));
 if(data.state==='r109_queued'){const stop=statsNode('button','Остановить будущие этапы');stop.type='button';stop.onclick=async()=>{stop.disabled=true;try{const result=await adminRequest('/api/v1/admin/communication-tests/'+data.id+'/stop',{method:'POST',body:JSON.stringify({reason:'Остановлено администратором в тестовом интерфейсе'})});if(adminToken)renderCommunication(result);}catch(error){communicationError(error);}finally{stop.disabled=false;}};card.append(stop);}
 element('comm-detail').replaceChildren(card);
}
async function showCommunication(id){const sequence=++communicationsSequence;try{const result=await adminRequest('/api/v1/admin/communication-tests/'+id);if(sequence===communicationsSequence&&adminToken)renderCommunication(result);}catch(error){if(sequence===communicationsSequence)communicationError(error);}}
element('comm-form')?.addEventListener('submit',async event=>{
 event.preventDefault();const button=element('comm-preview-button');if(!adminToken)return;button.disabled=true;communicationPreview=undefined;element('comm-preview').replaceChildren();
 try{
  const now=new Date(),clauses=[];
  if(element('comm-all').checked)clauses.push({type:'all_eligible'});else{
   if(element('comm-paid').checked)clauses.push({type:'paid_topup'});
   if(element('comm-new').checked)clauses.push({type:'registered_between',from:new Date(now-7*86400000).toISOString(),to:now.toISOString()});
   if(element('comm-active').checked){if(!communicationSources?.activity_coverage_start)throw Error('История активности недоступна.');clauses.push({type:'active_between',from:communicationSources.activity_coverage_start,to:now.toISOString(),channel:'all'});}
   for(const selected of document.querySelectorAll('#comm-poll-catalog [data-poll-selected]:checked')){const group=selected.closest('fieldset');clauses.push({type:'poll_answer',poll_version_id:selected.dataset.pollSelected,option_ids:[...group.querySelectorAll('[data-poll-option]:checked')].map(o=>o.dataset.pollOption),match:group.querySelector('select').value});}
  }
  if(!clauses.length)throw Error('Выберите фильтр или явно отметьте всех доступных.');
  const draft={name:element('comm-name').value.trim(),expected_revision:'0',predicate:{combine:element('comm-combine').value,clauses}};
  const payload=JSON.stringify(draft);if(communicationSaveOperation?.payload!==payload)communicationSaveOperation={payload,key:crypto.randomUUID()};
  const saved=await adminRequest('/api/v1/admin/segments',{method:'POST',headers:{'Idempotency-Key':communicationSaveOperation.key},body:payload});if(!adminToken)return;await previewSavedSegment(saved);
 }catch(error){communicationError(error);}finally{button.disabled=!adminToken;}
});
if(element('comm-refresh'))element('comm-refresh').onclick=()=>void loadCommunications();

element('comm-form')?.addEventListener('input',()=>{communicationsSequence++;communicationPreview=undefined;communicationSaveOperation=undefined;element('comm-preview').replaceChildren();});


function legalNode(tag,text){const n=document.createElement(tag);n.textContent=text;return n;}
function showLegalDocument(container,doc){
 container.replaceChildren(legalNode('p',(doc.kind==='terms'?'Пользовательское соглашение':'Политика обработки данных')+' · версия '+(doc.version_revision??doc.revision??doc.version_id)+' · SHA-256 '+doc.hash));
 container.append(legalNode('p','Опубликовано: '+(doc.published_at??doc.created_at??'н/д')+' · Автор: '+(doc.actor_id??doc.created_by??'импорт исходного документа')));
 const content=document.createElement('div');content.className='legal-copy';
 if(window.renderLegal)window.renderLegal(content,doc);else content.textContent=doc.markdown;
 container.append(content);
}
function offerAdminConsent(docs){
 adminConsent=docs;legalSequence++;legalPreview=undefined;element('legal-review').hidden=true;element('legal-preview').disabled=true;
 element('admin-consent-docs').replaceChildren();
 for(const field of ['terms','privacy']){const detail=document.createElement('details');detail.append(legalNode('summary',field==='terms'?'Пользовательское соглашение':'Политика обработки данных'));const doc=docs.documents?.find(d=>d.kind===field);const view=document.createElement('div');showLegalDocument(view,{...doc,kind:field,markdown:docs[field]});detail.append(view);element('admin-consent-docs').append(detail);}
 element('admin-terms-read').checked=element('admin-privacy-read').checked=false;element('admin-accept-consent').disabled=true;
 for(const id of ['home','access','roster','statistics','communications','legal','polls','broadcasts','provider-settings','providers','studios','models','routes'])element('admin-'+id).hidden=true;
 element('admin-consent').hidden=false;sessionStatus.textContent='Необходимо актуальное согласие с обоими опубликованными документами.';
}
for(const id of ['admin-terms-read','admin-privacy-read'])element(id).onchange=()=>{element('admin-accept-consent').disabled=!element('admin-terms-read').checked||!element('admin-privacy-read').checked;};
element('admin-accept-consent').onclick=async()=>{
 if(!adminConsent||element('admin-accept-consent').disabled)return;
 const docs=adminConsent;element('admin-accept-consent').disabled=true;
 try{
  if(adminToken)await adminRequest('/api/v1/consents',{method:'POST',body:JSON.stringify({documents:docs.documents.map(({kind,version_id,hash})=>({kind,version_id,hash}))})});
  await startAdmin(docs);if(adminToken&&!adminConsent)navigateAdmin(route);
 }catch(error){sessionStatus.textContent=error.message;}finally{element('admin-accept-consent').disabled=!element('admin-terms-read').checked||!element('admin-privacy-read').checked;}
};
let legalCursor;
async function loadLegal(append=false){
 if(!adminToken)return;
 const seq=++legalSequence,kind=element('legal-kind').value;element('legal-status').textContent='Загрузка документов…';element('legal-preview').disabled=true;
 if(!append){legalCurrent=legalPreview=legalSource=legalDraft=undefined;legalCursor=undefined;element('legal-review').hidden=true;element('legal-history').replaceChildren();element('legal-current').replaceChildren();element('legal-markdown').value='';element('legal-reason').value='';element('legal-export-content').textContent='';}
 try{
  const doc=await adminRequest('/api/v1/legal/'+kind);
  const history=await adminRequest('/api/v1/admin/legal/'+kind+'/versions?limit=20'+(append&&legalCursor?'&cursor='+encodeURIComponent(legalCursor):''));
  if(seq!==legalSequence||!adminToken)return;
  legalCurrent=doc;showLegalDocument(element('legal-current'),doc);if(!append)element('legal-markdown').value=doc.markdown;
  for(const old of history.items){if(old.state==='draft'){legalDraft=old;if(!append){element('legal-markdown').value=old.markdown;element('legal-reason').value=old.reason??'';}}const item=document.createElement('article');item.append(legalNode('p','Версия '+(old.version_revision??old.revision)+' · '+({published:'Опубликована',superseded:'Историческая',draft:'Черновик'}[old.state]??old.state)+' · SHA-256 '+old.hash+' · '+(old.published_at??old.created_at??'')+' · '+(old.reason??'')));const details=document.createElement('details');details.append(legalNode('summary','Просмотреть текст'));const pre=document.createElement('pre');pre.textContent=old.markdown;details.append(pre);item.append(details);if(old.effective_at!=null||old.state==='published'){const rollback=legalNode('button','Подготовить откат версией '+(old.version_revision??old.revision));rollback.onclick=()=>void reviewLegal(old.id);item.append(rollback);}element('legal-history').append(item);}
  legalCursor=history.next_cursor;element('legal-more').hidden=!legalCursor;element('legal-status').textContent='Опубликованная версия загружена. Черновик не меняет согласие.';element('legal-preview').disabled=false;
 }catch(error){if(seq===legalSequence)element('legal-status').textContent=error.message;}
}
function invalidateLegalPreview(){legalPreview=legalSource=undefined;element('legal-review').hidden=true;element('legal-publish').disabled=true;}
element('legal-markdown').oninput=invalidateLegalPreview;element('legal-reason').oninput=invalidateLegalPreview;
element('legal-form').onsubmit=event=>{event.preventDefault();void reviewLegal();};
async function reviewLegal(source){
 if(!legalCurrent||!adminToken||mutationPending)return;
 const seq=legalSequence,kind=element('legal-kind').value,expected=legalCurrent.revision;
 const reason=element('legal-reason').value.trim();if(!reason){element('legal-status').textContent='Укажите описание изменения, в том числе для отката.';element('legal-reason').focus();return;}
 if(new TextEncoder().encode(element('legal-markdown').value).length>102400){element('legal-status').textContent='Документ превышает 100 KiB UTF-8.';return;}
 mutationPending=true;element('legal-preview').disabled=true;invalidateLegalPreview();
 try{
  const draft=source?{id:source}:await adminRequest('/api/v1/admin/legal/'+kind+'/draft',{method:'POST',body:JSON.stringify({markdown:element('legal-markdown').value,expected_revision:expected,reason})});
  if(!source){legalDraft=draft;legalCurrent={...legalCurrent,revision:draft.revision};}
  const result=await adminRequest('/api/v1/admin/legal/'+kind+'/preview',{method:'POST',body:JSON.stringify({draft_version:draft.id,expected_revision:legalCurrent.revision})});
  if(seq!==legalSequence||!adminToken)return;
  legalPreview=result.preview;legalSource=source;showLegalDocument(element('legal-preview-content'),result.document);element('legal-diff').textContent=typeof result.diff==='string'?result.diff:'Было:\n'+result.diff.before+'\n\nСтанет:\n'+result.diff.after;element('legal-approve').checked=false;element('legal-publish').disabled=true;element('legal-review').hidden=false;element('legal-publish').textContent=source?'Опубликовать откат новой версией':'Опубликовать новую версию';element('legal-status').textContent='Проверьте текст, изменения и необходимость нового согласия.';
 }catch(error){element('legal-status').textContent=error.message;}finally{mutationPending=false;element('legal-preview').disabled=!adminToken;}
}
element('legal-approve').onchange=()=>{element('legal-publish').disabled=!legalPreview||!element('legal-approve').checked;};
element('legal-publish').onclick=async()=>{
 if(!legalPreview||!legalCurrent||!element('legal-approve').checked||mutationPending)return;
 const kind=element('legal-kind').value,action=legalSource?'rollback':'publish';const body={expected_revision:legalPreview.revision??legalCurrent.revision,preview_id:legalPreview.id,fingerprint:legalPreview.fingerprint,reason:element('legal-reason').value.trim(),...(legalSource?{source_version:legalSource}:{})};
 mutationPending=true;element('legal-publish').disabled=true;
 try{await adminRequest('/api/v1/admin/legal/'+kind+'/'+action,{method:'POST',body:JSON.stringify(body)});invalidateLegalPreview();element('legal-status').textContent='Новая версия опубликована. Требуется актуальное согласие.';await loadLegal();}catch(error){invalidateLegalPreview();element('legal-status').textContent=error.message+' Публикацию автоматически не повторяем: обновите историю.';}finally{mutationPending=false;}
};
element('legal-kind').onchange=()=>void loadLegal();element('legal-reload').onclick=()=>void loadLegal();element('legal-more').onclick=()=>void loadLegal(true);
element('legal-cancel').onclick=async()=>{
 if(mutationPending)return;
 invalidateLegalPreview();
 if(legalDraft&&adminToken){
  mutationPending=true;
  try{await adminRequest('/api/v1/admin/legal/'+element('legal-kind').value+'/draft',{method:'DELETE',body:JSON.stringify({expected_revision:legalCurrent.revision,reason:'Отмена сохранённого черновика администратором'})});legalDraft=undefined;await loadLegal();}catch(error){element('legal-status').textContent=error.message+' Обновите историю для проверки отмены.';return;}finally{mutationPending=false;}
 }
 element('legal-markdown').value=legalCurrent?.markdown??'';element('legal-reason').value='';element('legal-status').textContent='Изменения отменены. Опубликованная версия сохранена.';
};
element('legal-export').onclick=async()=>{try{const data=await adminRequest('/api/v1/legal/export');if(!adminToken)return;element('legal-export-content').textContent=JSON.stringify(data,null,2);element('legal-export-content').hidden=false;element('legal-status').textContent='Воспроизводимый экспорт документов и собственных согласий.';}catch(error){element('legal-status').textContent=error.message;}};

// R1-10 uses the same scoped ADMIN session and saved R1-09 audiences.
function resetPolls(){
 pollSequence++;pollDraft=pollPreview=pollCursor=pollSaveOperation=pollResultId=undefined;pollSegments=[];
 for(const id of ['poll-history','poll-preview','poll-results'])element(id)?.replaceChildren();
 for(const id of ['poll-title','poll-question','poll-options'])if(element(id))element(id).value='';
 if(element('poll-form'))element('poll-form').hidden=true;
 if(element('poll-status'))element('poll-status').textContent='';
 element('poll-segment')?.replaceChildren();
}
function pollError(error){if(adminToken)element('poll-status').textContent=error.status===409?'Опрос или аудитория изменились. Получите новый предпросмотр.':error.message;}
async function loadPolls(more=false){
 const seq=++pollSequence;if(!adminToken)return;element('poll-status').textContent='Загрузка…';
 try{
  const [history,segments]=await Promise.all([adminRequest('/api/v1/admin/campaigns?kind=poll&limit=20'+(more&&pollCursor?'&cursor='+encodeURIComponent(pollCursor):'')),adminRequest('/api/v1/admin/segments?limit=50')]);
  if(seq!==pollSequence||!adminToken||route!=='polls')return;
  pollSegments=segments.items;element('poll-segment').replaceChildren();
  for(const segment of pollSegments){const option=document.createElement('option');option.value=segment.id;option.textContent=segment.name+' · ревизия '+segment.revision;element('poll-segment').append(option);}
  if(!more)element('poll-history').replaceChildren();
  if(!history.items.length&&!more)element('poll-history').append(statsNode('p','Опросов пока нет. Создайте первый опрос.','muted'));
  for(const item of history.items){const button=statsNode('button',(item.title??item.question)+' · '+item.state+' · '+(item.created_at??'Дата н/д'));button.type='button';button.onclick=()=>void (item.state==='draft'?openPollDraft(item.id):showPoll(item.id));element('poll-history').append(button);}
  pollCursor=history.next_cursor;element('poll-more').hidden=!pollCursor;
  element('poll-status').textContent=pollSegments.length?'Данные загружены. Реальная отправка выключена.':'Сначала сохраните аудиторию в разделе коммуникаций.';
 }catch(error){if(seq===pollSequence)pollError(error);}
}
function renderPollResults(data){
 pollResultId=data.id;
 const card=statsNode('section',undefined,'card');card.append(statsNode('h2',data.title??data.question??'Результаты опроса'),statsNode('p','Состояние: '+data.state),statsNode('p','Срез: '+(data.as_of??'н/д'),'muted'));
 card.append(statsNode('p','Принято Telegram: '+(data.platform_accepted??'н/д')+' · принято изолированным транспортом: '+(data.test_transport_accepted??'н/д')+' · прочтение: н/д'));
 card.append(statsNode('p','Ответивших: '+(data.answered_users??'н/д')+' · доля ответивших: '+(data.response_rate_percent===null||data.response_rate_percent===undefined?'н/д':data.response_rate_percent+'%')));
 for(const option of data.options??[]){const count=option.count??null,percent=option.percent??null;const row=statsNode('div',undefined,'poll-result-row');row.append(statsNode('p',option.text+': '+(count??'н/д')+' · '+(percent===null?'н/д':percent+'%')));if(percent!==null){const meter=document.createElement('progress');meter.max=100;meter.value=Number(percent);meter.setAttribute('aria-label',option.text);row.append(meter);}card.append(row);}
 card.append(statsNode('p',data.definitions??'Распределение — по актуальным сохранённым ответам. При нескольких вариантах сумма долей может превышать 100%. Время ответа Telegram неизвестно; показывается время получения.','muted'));
 element('poll-results').replaceChildren(card);
}
async function showPoll(id){const seq=++pollSequence;try{const data=await adminRequest('/api/v1/admin/campaigns/'+id+'/results?source='+element('poll-result-source').value);if(seq===pollSequence&&adminToken)renderPollResults(data);}catch(error){if(seq===pollSequence)pollError(error);}}
element('poll-new').onclick=()=>{pollDraft=pollPreview=pollSaveOperation=undefined;element('poll-preview').replaceChildren();element('poll-form').hidden=false;element('poll-question').focus();};
element('poll-refresh').onclick=()=>void loadPolls();element('poll-more').onclick=()=>void loadPolls(true);
element('poll-cancel').onclick=()=>{pollSequence++;pollDraft=pollPreview=undefined;element('poll-preview').replaceChildren();element('poll-form').hidden=true;};
element('poll-form').addEventListener('input',()=>{pollPreview=undefined;element('poll-preview').replaceChildren();});
element('poll-form').addEventListener('submit',async event=>{
 event.preventDefault();if(!adminToken)return;const seq=++pollSequence;const button=element('poll-preview-button');button.disabled=true;pollPreview=undefined;element('poll-preview').replaceChildren();
 try{
  const selected=pollSegments.find(s=>s.id===element('poll-segment').value);if(!selected)throw Error('Сначала сохраните аудиторию.');
  const options=element('poll-options').value.split('\n').map(s=>s.trim()).filter(Boolean);if(options.length<2||options.length>10||options.some(s=>s.length>100))throw Error('Нужно от 2 до 10 вариантов, каждый не длиннее 100 символов.');
  const body={kind:'poll',title:element('poll-title').value.trim(),expected_revision:pollDraft?.revision??'0',segment_id:selected.id,segment_revision:selected.revision,reason:'Сохранение функционального тестового опроса',content:{question:element('poll-question').value.trim(),options:options.map(text=>({id:crypto.randomUUID(),text})),multiple_answers:element('poll-multiple').checked,anonymous:false,close_at:null}};
  const payload=JSON.stringify(body);if(pollSaveOperation?.payload!==payload)pollSaveOperation={payload,key:crypto.randomUUID()};
  const saved=await adminRequest('/api/v1/admin/campaigns'+(pollDraft?'/'+pollDraft.id+'/draft':''),{method:pollDraft?'PUT':'POST',headers:{'Idempotency-Key':pollSaveOperation.key},body:payload});if(seq!==pollSequence||!adminToken)return;pollDraft=saved;
  const data=await adminRequest('/api/v1/admin/campaigns/'+saved.id+'/preview',{method:'POST',body:JSON.stringify({expected_revision:saved.revision})});if(seq!==pollSequence||!adminToken)return;pollPreview=data;
  const card=statsNode('section',undefined,'card'),rendered=data.rendered??body.content;card.append(statsNode('h2','Предпросмотр'),statsNode('h3',rendered.question));for(const option of rendered.options)card.append(statsNode('p','○ '+option.text));card.append(statsNode('p',rendered.multiple_answers?'Можно выбрать несколько вариантов':'Один вариант'),statsNode('p','Неанонимный опрос. Ответы видны администратору и используются для сегментов.','notice'),statsNode('p','Уникальных получателей: '+data.audience.unique_count),statsNode('p','Ревизия: '+saved.revision+' · действует до '+data.preview.expires_at,'muted'));
  const label=statsNode('label'),check=document.createElement('input');check.type='checkbox';check.id='poll-test-confirm';label.append(check,document.createTextNode(' Подтверждаю только изолированную тестовую доставку. Telegram не вызывается.'));card.append(label);
  const send=statsNode('button','Выполнить изолированный тест');send.type='button';send.disabled=true;check.onchange=()=>send.disabled=!check.checked;
  send.onclick=async()=>{if(!check.checked||pollPreview!==data)return;send.disabled=true;try{const result=await adminRequest('/api/v1/admin/campaigns/'+saved.id+'/test-send',{method:'POST',body:JSON.stringify({preview_id:data.preview.preview_id,fingerprint:data.preview.fingerprint,expected_revision:saved.revision,reason:'Подтверждённый изолированный тест',isolated:true})});if(seq!==pollSequence||!adminToken)return;element('poll-result-source').value='isolated';renderPollResults(result);if(result.state==='r109_queued'){check.checked=false;send.disabled=true;element('poll-status').textContent='Обработано до 50 получателей. Остаток ждёт следующего подтверждения изолированного теста. Отправки Telegram не было.';}else{pollPreview=undefined;element('poll-status').textContent='Изолированная доставка завершена. Отправки Telegram не было.';element('poll-form').hidden=true;element('poll-preview').replaceChildren();}}catch(error){pollPreview=undefined;element('poll-preview').replaceChildren();pollError(error);}};
  card.append(send);element('poll-preview').replaceChildren(card);element('poll-status').textContent='Проверьте вопрос, варианты и аудиторию. Тест требует подтверждения.';
 }catch(error){if(seq===pollSequence)pollError(error);}finally{button.disabled=!adminToken;}
});

function renderPollChoices(polls){
 const host=element('comm-poll-catalog');host.replaceChildren();
 if(!polls.length){host.append(statsNode('p','Прошлых опросов с подтверждённой отправкой Telegram пока нет. Изолированные тесты сюда не входят.','muted'));return;}
 for(const poll of polls){const field=document.createElement('fieldset'),legend=document.createElement('legend'),label=statsNode('label'),check=document.createElement('input');check.type='checkbox';check.dataset.pollSelected=poll.id;label.append(check,document.createTextNode(' '+poll.title));legend.append(label);field.append(legend,statsNode('p',poll.question));
  for(const option of poll.options){const line=statsNode('label'),input=document.createElement('input');input.type='checkbox';input.dataset.pollOption=option.id;line.append(input,document.createTextNode(' '+option.text));field.append(line);}
  const match=document.createElement('select');for(const [value,text]of [['any','Любой из выбранных вариантов'],['all','Все выбранные варианты']]){const option=document.createElement('option');option.value=value;option.textContent=text;match.append(option);}match.setAttribute('aria-label','Сочетание вариантов '+poll.title);field.append(match,statsNode('p','Без выбора варианта — любой актуальный ответ. Внешний ALL/ANY сочетает разные опросы.','muted'));host.append(field);
 }
}

async function openPollDraft(id){const seq=++pollSequence;try{const data=await adminRequest('/api/v1/admin/campaigns/'+id);if(seq!==pollSequence||!adminToken)return;pollDraft=data;pollPreview=pollSaveOperation=undefined;element('poll-title').value=data.title;element('poll-question').value=data.content.question;element('poll-options').value=data.content.options.map(o=>o.text).join('\n');element('poll-multiple').checked=data.content.multiple_answers;element('poll-segment').value=data.segment_id;element('poll-form').hidden=false;element('poll-preview').replaceChildren();element('poll-status').textContent='Черновик загружен. Сохранение создаст новую неизменяемую версию.';}catch(error){if(seq===pollSequence)pollError(error);}}

element('poll-result-source').onchange=()=>{if(pollResultId)void showPoll(pollResultId);};

// R1-11: versioned messages reuse the scoped session, library and R109 audience.
function broadcastState(value){return ({draft:'Черновик',r109_queued:'В очереди',queued:'В очереди',sending:'Доставка',done:'Завершена',completed:'Завершена',partial:'Частично выполнена',stopped:'Остановлена'})[value]??value;}
function clearBroadcastUrls(){for(const url of broadcastUrls)URL.revokeObjectURL(url);broadcastUrls=[];}
function resetBroadcasts(){broadcastSequence++;broadcastDraft=broadcastPreview=broadcastCursor=broadcastOperation=broadcastLibraryCursor=broadcastResultId=undefined;broadcastSegments=[];broadcastMedia=[];broadcastButtons=[];broadcastEntities=[];clearBroadcastUrls();for(const id of ['broadcast-title','broadcast-text'])if(element(id))element(id).value='';for(const id of ['broadcast-preview','broadcast-results','broadcast-history','broadcast-library','broadcast-selected-media','broadcast-buttons','broadcast-segment'])element(id)?.replaceChildren();if(element('broadcast-form'))element('broadcast-form').hidden=true;if(element('broadcast-status'))element('broadcast-status').textContent='';}
function invalidateBroadcastPreview(){broadcastPreview=undefined;element('broadcast-preview').replaceChildren();clearBroadcastUrls();}
function broadcastError(error){const messages={UNSAFE_URL:'Допускаются HTTPS-ссылки на flowgen.jcmir.ru и admin.flowgen.jcmir.ru.',MEDIA_UNAVAILABLE:'Файл недоступен или больше не принадлежит вам.',MEDIA_CHANGED:'Файл изменился. Выберите его заново.',TELEGRAM_LIMIT:'Проверьте длину текста, подписи и число файлов.'};if(adminToken)element('broadcast-status').textContent=messages[error.code]??(error.status===409?'Черновик или аудитория изменились. Получите новый предпросмотр.':error.message);}
async function loadBroadcasts(more=false){
 const seq=++broadcastSequence;if(!more)invalidateBroadcastPreview();if(!adminToken)return;element('broadcast-status').textContent='Загрузка…';
 try{const [page,segments]=await Promise.all([adminRequest('/api/v1/admin/campaigns?kind=broadcast&limit=20'+(more&&broadcastCursor?'&cursor='+encodeURIComponent(broadcastCursor):'')),adminRequest('/api/v1/admin/segments?limit=50')]);if(seq!==broadcastSequence||!adminToken||route!=='broadcasts')return;
  broadcastSegments=segments.items;const selected=element('broadcast-segment').value;element('broadcast-segment').replaceChildren();for(const segment of broadcastSegments){const option=document.createElement('option');option.value=segment.id;option.textContent=segment.name+' · ревизия '+segment.revision;element('broadcast-segment').append(option);}if(selected)element('broadcast-segment').value=selected;
  if(!more)element('broadcast-history').replaceChildren();if(!page.items.length&&!more)element('broadcast-history').append(statsNode('p','Рассылок пока нет. Создайте первое сообщение.','muted'));
  for(const item of page.items){const button=statsNode('button',item.title+' · '+broadcastState(item.state)+' · '+(item.created_at??'Дата н/д'));button.type='button';button.onclick=()=>void (item.state==='draft'?openBroadcastDraft(item.id):showBroadcast(item.id));element('broadcast-history').append(button);}
  broadcastCursor=page.next_cursor;element('broadcast-more').hidden=!broadcastCursor;element('broadcast-status').textContent=broadcastSegments.length?'Данные загружены. Доставка только изолированная.':'Сначала сохраните аудиторию в разделе коммуникаций.';
 }catch(error){if(seq===broadcastSequence)broadcastError(error);}
}
function formatBroadcastText(host,text,entities){
 host.replaceChildren();const tags={bold:'strong',italic:'em',underline:'u',strikethrough:'s',code:'code',pre:'pre',spoiler:'span',blockquote:'blockquote'};
 const points=[...new Set([0,text.length,...entities.flatMap(e=>[e.offset,e.offset+e.length])])].sort((a,b)=>a-b);
 for(let i=0;i<points.length-1;i++){const start=points[i],end=points[i+1];let node=document.createTextNode(text.slice(start,end));for(const e of entities.filter(e=>e.offset<=start&&e.offset+e.length>=end)){const tag=tags[e.type];if(!tag)continue;const wrapper=document.createElement(tag);if(e.type==='spoiler')wrapper.className='broadcast-spoiler';wrapper.append(node);node=wrapper;}host.append(node);}
}
function renderBroadcastMediaSelection(){const host=element('broadcast-selected-media');host.replaceChildren();broadcastMedia.forEach((media,index)=>{const li=statsNode('li',media.label??media.kind+' · '+media.id);for(const [text,delta]of [['↑',-1],['↓',1]]){const button=statsNode('button',text);button.type='button';button.setAttribute('aria-label',(delta<0?'Выше':'Ниже')+' '+(index+1));button.disabled=index+delta<0||index+delta>=broadcastMedia.length;button.onclick=()=>{[broadcastMedia[index],broadcastMedia[index+delta]]=[broadcastMedia[index+delta],broadcastMedia[index]];invalidateBroadcastPreview();renderBroadcastMediaSelection();};li.append(button);}const remove=statsNode('button','Убрать');remove.type='button';remove.onclick=()=>{broadcastMedia.splice(index,1);invalidateBroadcastPreview();renderBroadcastMediaSelection();};li.append(remove);host.append(li);});}
async function loadBroadcastLibrary(more=false){
 if(!adminToken)return;const seq=broadcastSequence,kind=element('broadcast-media-kind').value;element('broadcast-media-load').disabled=true;
 try{const data=await adminRequest('/api/v1/works?kind='+kind+'&limit=5'+(more&&broadcastLibraryCursor?'&cursor='+encodeURIComponent(broadcastLibraryCursor):''));if(seq!==broadcastSequence||!adminToken)return;if(!more)element('broadcast-library').replaceChildren();if(!data.items.length&&!more)element('broadcast-library').append(statsNode('p','Сохранённых работ этого вида пока нет.','muted'));
  for(const work of data.items){const row=statsNode('div',undefined,'broadcast-library-item');row.append(statsNode('span',work.excerpt||'Без описания'));const add=statsNode('button',work.media.state==='available'?'Добавить':'Файл недоступен');add.type='button';add.disabled=work.media.state!=='available';add.onclick=()=>{if(broadcastMedia.length>=10){element('broadcast-status').textContent='В альбоме допускается до10 файлов.';return;}if(broadcastMedia.some(m=>m.kind===kind&&m.id===work.id)){element('broadcast-status').textContent='Этот файл уже выбран.';return;}broadcastMedia.push({kind,id:work.id,label:work.excerpt||kind+' · '+work.id});invalidateBroadcastPreview();renderBroadcastMediaSelection();};row.append(add);element('broadcast-library').append(row);}
  broadcastLibraryCursor=data.next_cursor;element('broadcast-media-more').hidden=!broadcastLibraryCursor;
 }catch(error){broadcastError(error);}finally{element('broadcast-media-load').disabled=!adminToken;}
}
function renderBroadcastButtons(){const host=element('broadcast-buttons');host.replaceChildren();broadcastButtons.forEach((value,index)=>{const field=statsNode('fieldset'),legend=statsNode('legend','Кнопка '+(index+1));field.append(legend);for(const [key,label,max]of [['label','Надпись',128],['url','HTTPS-адрес',2048]]){const line=statsNode('label',label),input=document.createElement('input');input.value=value[key];input.maxLength=max;input.dataset.buttonField=key;input.dataset.buttonId=value.id;input.required=true;input.oninput=()=>{value[key]=input.value;invalidateBroadcastPreview();};line.append(input);field.append(line);}const style=document.createElement('select');style.setAttribute('aria-label','Стиль кнопки '+(index+1));for(const [key,label]of [['default','Обычный'],['primary','Основной'],['success','Успех'],['danger','Внимание']]){const option=document.createElement('option');option.value=key;option.textContent=label;style.append(option);}style.value=value.style;style.onchange=()=>{value.style=style.value;invalidateBroadcastPreview();};field.append(style);for(const [label,delta]of [['Выше',-1],['Ниже',1]]){const button=statsNode('button',label);button.type='button';button.disabled=index+delta<0||index+delta>=broadcastButtons.length;button.onclick=()=>{[broadcastButtons[index],broadcastButtons[index+delta]]=[broadcastButtons[index+delta],broadcastButtons[index]];invalidateBroadcastPreview();renderBroadcastButtons();};field.append(button);}const remove=statsNode('button','Удалить кнопку');remove.type='button';remove.onclick=()=>{broadcastButtons.splice(index,1);invalidateBroadcastPreview();renderBroadcastButtons();};field.append(remove);host.append(field);});element('broadcast-add-button').disabled=broadcastButtons.length>=8;}
function broadcastBody(){const segment=broadcastSegments.find(s=>s.id===element('broadcast-segment').value);if(!segment)throw Error('Сначала сохраните аудиторию.');const text=element('broadcast-text').value;if(broadcastMedia.length&&text.length>1024)throw Error('Подпись к медиа не должна превышать1024 символа.');if(!text.trim()&&!broadcastMedia.length)throw Error('Добавьте текст или медиа.');const buttons=[];for(let i=0;i<broadcastButtons.length;i+=2)buttons.push(broadcastButtons.slice(i,i+2).map(b=>({...b})));
 return {kind:'broadcast',title:element('broadcast-title').value.trim(),expected_revision:broadcastDraft?.revision??'0',segment_id:segment.id,segment_revision:segment.revision,reason:'Сохранение изолированной тестовой рассылки',content:{text,parse_entities:broadcastEntities.map(e=>({...e})),media:broadcastMedia.map(m=>({type:m.kind==='image'?'photo':'video',work_id:m.id})),buttons}};
}
async function saveBroadcastDraft(){const body=broadcastBody(),payload=JSON.stringify(body);if(broadcastOperation?.payload!==payload)broadcastOperation={payload,key:crypto.randomUUID()};const dto=await adminRequest('/api/v1/admin/campaigns'+(broadcastDraft?'/'+broadcastDraft.id+'/draft':''),{method:broadcastDraft?'PUT':'POST',headers:{'Idempotency-Key':broadcastOperation.key},body:payload});broadcastDraft=dto;return dto;}
async function broadcastMediaPreview(host,media,seq){
 for(const item of media){const kind=item.type==='photo'?'image':item.type==='video'?'video':item.kind,id=item.work_id??item.id;const path='/api/v1/works/'+encodeURIComponent(kind)+'/'+encodeURIComponent(id);const response=await fetch(path,{headers:{Authorization:'Bearer '+adminToken,'X-Contract-Version':'r1'}});if([401,403].includes(response.status)){sessionFailure('Доступ недоступен или отозван. Войдите заново через Telegram.');throw Error('Доступ к медиа отозван.');}if(!response.ok)throw Error('Медиа недоступно. Обновите черновик.');const blob=await response.blob();if(seq!==broadcastSequence||!adminToken)return;const url=URL.createObjectURL(blob);broadcastUrls.push(url);const node=document.createElement(kind==='video'?'video':'img');node.src=url;node.className='broadcast-media-preview';if(kind==='video'){node.controls=true;node.preload='metadata';}else node.alt='Медиа сообщения';host.append(node);}
}
async function renderBroadcastPreview(data,dto,seq){
 const content=data.rendered.content??data.rendered;
 const card=statsNode('section',undefined,'card');card.append(statsNode('h2','Предпросмотр сообщения'));const text=statsNode('div',undefined,'broadcast-formatted');formatBroadcastText(text,content.text,content.parse_entities??[]);const media=statsNode('div',undefined,'broadcast-media-grid');card.append(media,text);element('broadcast-preview').replaceChildren(card);await broadcastMediaPreview(media,content.media??[],seq);if(seq!==broadcastSequence||!adminToken)return;
 if((content.media??[]).length>1&&content.buttons?.length)card.append(statsNode('p','Этап2 — отдельное сообщение: «'+(data.rendered.stages?.find(s=>s.stage==='companion')?.text??'Действия к сообщению выше')+'». Принятый альбом повторно не отправляется.','notice'));
 for(const row of content.buttons??[]){const buttons=statsNode('div',undefined,'actions');for(const value of row){const button=statsNode('button',value.label,'broadcast-button-'+value.style);button.type='button';button.disabled=true;button.title=value.url;buttons.append(button);}card.append(buttons);}
 card.append(statsNode('p','Уникальных получателей: '+data.audience.unique_count),statsNode('p','Актуальное согласие и допуск обязательны. Сегмент: '+(broadcastSegments.find(s=>s.id===dto.segment_id)?.name??'Сохранённая аудитория')+' · ревизия '+dto.segment_revision,'muted'),statsNode('p','Версия сообщения: '+dto.revision+' · preview до '+data.preview.expires_at,'muted'));
 const exclusions={no_consent:'Нет актуального согласия',no_admission:'Нет допуска / заблокирован',unreachable:'Нет доступного личного чата',opted_out:'Отказ от коммуникаций',not_matching:'Не соответствуют фильтрам'};for(const exclusion of data.audience.exclusions??[])card.append(statsNode('p',(exclusions[exclusion.reason]??exclusion.reason)+': '+exclusion.count,'muted'));
 const label=statsNode('label'),check=document.createElement('input');check.type='checkbox';check.id='broadcast-test-confirm';label.append(check,document.createTextNode(' Подтверждаю изолированный тест этой версии сообщения и аудитории. Реальной отправки не будет.'));card.append(label);const send=statsNode('button','Выполнить изолированную доставку');send.type='button';send.disabled=true;check.onchange=()=>send.disabled=!check.checked;
 send.onclick=async()=>{if(!check.checked||broadcastPreview!==data)return;send.disabled=true;try{const result=await adminRequest('/api/v1/admin/campaigns/'+dto.id+'/test-send',{method:'POST',body:JSON.stringify({expected_revision:dto.revision,preview_id:data.preview.preview_id??data.preview.id,fingerprint:data.preview.fingerprint,reason:'Явно подтверждённая изолированная доставка',isolated:true})});if(seq!==broadcastSequence||!adminToken)return;renderBroadcastResults(result);if((result.queue_state??result.state)==='r109_queued'){check.checked=false;send.disabled=true;element('broadcast-status').textContent='Часть получателей обработана. Подтвердите следующий изолированный этап или остановите очередь.';}else{invalidateBroadcastPreview();element('broadcast-form').hidden=true;element('broadcast-status').textContent='Изолированная доставка завершена. Отправки Telegram не было.';}}catch(error){invalidateBroadcastPreview();broadcastError(error);}};card.append(send);element('broadcast-status').textContent='Проверьте текст, медиа, кнопки и аудиторию. Доставка требует подтверждения.';
}
function renderBroadcastResults(data){
 broadcastResultId=data.id;const card=statsNode('section',undefined,'card');card.append(statsNode('h2',data.title??'Результат рассылки'),statsNode('p','Статус: '+broadcastState(data.state)),statsNode('p','Срез: '+(data.as_of??'н/д'),'muted'),statsNode('p','Получателей: '+(data.recipient_count??'н/д')),statsNode('p','Принято Telegram: '+(data.platform_accepted??'н/д')+' · принято изолированным транспортом: '+(data.test_transport_accepted??'н/д')+' · прочтение: н/д'));
 const names={pending:'Ожидает',claimed:'Обрабатывается',sending:'Передаётся транспорту',sent:'Принято транспортом',unknown:'Результат неизвестен',error:'Ошибка',unavailable:'Недоступен',suppressed:'Исключён',opted_out:'Отозвано согласие',stopped:'Остановлено'};for(const [key,value]of Object.entries(data.counts??data.queue_counts??{}))card.append(statsNode('p',(names[key]??key)+': '+value));
 for(const stage of data.stages??[])card.append(statsNode('p',(({album:'Альбом',companion:'Сообщение с кнопками',primary:'Основное сообщение'})[stage.stage]??stage.stage)+': '+(names[stage.status]??stage.status)+(stage.count?' · '+stage.count:'')+(stage.safe_error?' · '+stage.safe_error:'')));
 const errorLabels={RETRY_AFTER:'Платформа попросила повторить позже',CONSENT_WITHDRAWN:'Актуальное согласие отозвано',CAMPAIGN_STOPPED:'Кампания остановлена',PRIOR_DISPATCH_UNKNOWN:'Результат предыдущей попытки неизвестен',RETRY_BUDGET_EXHAUSTED:'Бюджет повторов исчерпан',MEDIA_CHANGED:'Медиа изменилось',MEDIA_UNAVAILABLE:'Медиа недоступно'};
 for(const error of data.stage_errors??[])card.append(statsNode('p','Ошибка этапа '+error.stage+': '+(errorLabels[error.safe_error]??error.safe_error??error.status),'notice'));
 if(data.stage_errors_truncated)card.append(statsNode('p','Показаны первые100 ошибок.','muted'));
 const clicks=data.clicks??{};card.append(statsNode('p','Неподтверждённые посещения: '+(clicks.unverified_visits??'н/д'),'muted'));card.append(statsNode('p','Переходы: '+(clicks.total??'н/д')+' · уникальных получателей: '+(clicks.unique??'н/д')+' · CTR: '+(clicks.ctr===null||clicks.ctr===undefined?'н/д':clicks.ctr+'%')));for(const button of clicks.buttons??[])card.append(statsNode('p',(button.label??button.button_id)+': переходов '+(button.total??'н/д')+' · уникальных '+(button.unique??'н/д')+' · CTR '+(button.ctr===null||button.ctr===undefined?'н/д':button.ctr+'%')));
 card.append(statsNode('p',data.definitions??'Учитываются подтверждённые переходы по сохранённой кнопке. Повторный переход увеличивает общее число, но не уникальных получателей. Блокировки бота и прочтение недоступны.','muted'));
 if((data.queue_state??data.state)==='r109_queued'&&Number((data.counts??{}).pending??0)>0){const retry=statsNode('button','Продолжить изолированный тест');retry.type='button';retry.onclick=async()=>{retry.disabled=true;try{const result=await adminRequest('/api/v1/admin/campaigns/'+data.id+'/retry',{method:'POST',body:JSON.stringify({expected_revision:data.revision,reason:'Явное продолжение разрешённых pending retries'})});if(adminToken){renderBroadcastResults(result);element('broadcast-status').textContent=(result.queue_state??result.state)==='r109_queued'?'Ожидается разрешённое время повторной попытки. Бюджет повторов не сброшен.':'Изолированный тест обработан.';}}catch(error){broadcastError(error);}finally{retry.disabled=!adminToken;}};card.append(retry);}
 if(['r109_queued','queued','sending'].includes(data.queue_state??data.state)){const label=statsNode('label'),check=document.createElement('input');check.type='checkbox';label.append(check,document.createTextNode(' Подтверждаю остановку будущих этапов'));card.append(label);const stop=statsNode('button','Остановить рассылку');stop.type='button';stop.disabled=true;check.onchange=()=>stop.disabled=!check.checked;stop.onclick=async()=>{stop.disabled=true;try{const result=await adminRequest('/api/v1/admin/campaigns/'+data.id+'/stop',{method:'POST',body:JSON.stringify({expected_revision:data.revision,reason:'Остановлено администратором в тестовом интерфейсе'})});if(adminToken)renderBroadcastResults(result);}catch(error){broadcastError(error);}};card.append(stop);}
 element('broadcast-results').replaceChildren(card);
}
async function showBroadcast(id){const seq=++broadcastSequence;try{const data=await adminRequest('/api/v1/admin/campaigns/'+id+'/results');if(seq===broadcastSequence&&adminToken)renderBroadcastResults(data);}catch(error){if(seq===broadcastSequence)broadcastError(error);}}
async function openBroadcastDraft(id){const seq=++broadcastSequence;try{const data=await adminRequest('/api/v1/admin/campaigns/'+id);if(seq!==broadcastSequence||!adminToken)return;broadcastDraft=data;broadcastPreview=broadcastOperation=undefined;element('broadcast-title').value=data.title;element('broadcast-text').value=data.content.text;broadcastEntities=data.content.parse_entities??[];broadcastMedia=(data.content.media??[]).map(m=>({kind:m.type==='photo'?'image':'video',id:m.work_id}));broadcastButtons=(data.content.buttons??[]).flat().map(b=>({...b}));element('broadcast-segment').value=data.segment_id;element('broadcast-form').hidden=false;invalidateBroadcastPreview();renderBroadcastButtons();renderBroadcastMediaSelection();element('broadcast-status').textContent='Сохранённая версия черновика загружена.';}catch(error){if(seq===broadcastSequence)broadcastError(error);}}
element('broadcast-new').onclick=()=>{broadcastDraft=broadcastPreview=broadcastOperation=undefined;broadcastMedia=[];broadcastButtons=[];broadcastEntities=[];element('broadcast-title').value='';element('broadcast-text').value='';invalidateBroadcastPreview();renderBroadcastButtons();renderBroadcastMediaSelection();element('broadcast-form').hidden=false;element('broadcast-title').focus();};
element('broadcast-refresh').onclick=()=>void loadBroadcasts();element('broadcast-more').onclick=()=>void loadBroadcasts(true);element('broadcast-media-load').onclick=()=>void loadBroadcastLibrary();element('broadcast-media-more').onclick=()=>void loadBroadcastLibrary(true);element('broadcast-media-kind').onchange=()=>{broadcastLibraryCursor=undefined;element('broadcast-library').replaceChildren();element('broadcast-media-more').hidden=true;};
element('broadcast-add-button').onclick=()=>{if(broadcastButtons.length>=8)return;broadcastButtons.push({id:crypto.randomUUID(),label:'',url:'',style:'default'});invalidateBroadcastPreview();renderBroadcastButtons();};
element('broadcast-form').addEventListener('input',()=>invalidateBroadcastPreview());element('broadcast-segment').onchange=()=>invalidateBroadcastPreview();
element('broadcast-text').addEventListener('input',()=>{if(broadcastEntities.length)element('broadcast-status').textContent='Текст изменён: примените форматирование к новому выделению.';broadcastEntities=[];});
for(const button of document.querySelectorAll('#broadcast-format [data-format]'))button.onclick=()=>{const text=element('broadcast-text'),type=button.dataset.format;if(type==='clear'){broadcastEntities=[];invalidateBroadcastPreview();return;}const start=text.selectionStart,end=text.selectionEnd;if(end<=start){element('broadcast-status').textContent='Сначала выделите текст для оформления.';return;}broadcastEntities=broadcastEntities.filter(e=>e.offset+e.length<=start||e.offset>=end);broadcastEntities.push({type,offset:start,length:end-start});invalidateBroadcastPreview();element('broadcast-status').textContent='Форматирование применено. Проверьте предпросмотр.';};
element('broadcast-cancel').onclick=()=>{broadcastSequence++;invalidateBroadcastPreview();element('broadcast-form').hidden=true;};
element('broadcast-save').onclick=async()=>{if(!adminToken)return;const button=element('broadcast-save');button.disabled=true;try{await saveBroadcastDraft();if(adminToken)element('broadcast-status').textContent='Черновик сохранён. Доставка не запускалась.';}catch(error){broadcastError(error);}finally{button.disabled=!adminToken;}};
element('broadcast-form').addEventListener('submit',async event=>{event.preventDefault();if(!adminToken)return;const seq=++broadcastSequence,button=element('broadcast-preview-button');button.disabled=true;invalidateBroadcastPreview();try{const dto=await saveBroadcastDraft();if(seq!==broadcastSequence||!adminToken)return;const data=await adminRequest('/api/v1/admin/campaigns/'+dto.id+'/preview',{method:'POST',body:JSON.stringify({expected_revision:dto.revision})});if(seq!==broadcastSequence||!adminToken)return;broadcastPreview=data;await renderBroadcastPreview(data,dto,seq);}catch(error){if(seq===broadcastSequence){invalidateBroadcastPreview();broadcastError(error);}}finally{button.disabled=!adminToken;}});


// R112 uses only the canonical provider registry and existing scoped session.
function resetProviders(){
 providerSequence++;providerCurrent=providerPreview=providerCursor=providerHistoryCursor=providerRollback=undefined;providerTested=providerDirty=false;providerTemplates={};
 for(const id of ['provider-list','provider-detail','provider-history','provider-validation','provider-fixture'])element(id)?.replaceChildren();
 for(const id of ['provider-key','provider-title','provider-base','provider-operations','provider-reason'])if(element(id))element(id).value='';
 if(element('provider-form'))element('provider-form').hidden=true;
 if(element('provider-status'))element('provider-status').textContent='';
 if(element('provider-more'))element('provider-more').hidden=true;
 if(element('provider-history-more'))element('provider-history-more').hidden=true;
 invalidateProvider();
}
const providerPath=()=>'/api/v1/admin/providers/'+encodeURIComponent(providerCurrent.provider_key);
function providerError(error){element('provider-status').textContent=error.message+(error.code?' · '+error.code:'');}
function providerNode(tag,text){const n=document.createElement(tag);n.textContent=text;return n;}
function providerJSON(container,value){const pre=providerNode('pre',JSON.stringify(value,null,2));container.replaceChildren(pre);}
function invalidateProvider(){providerPreview=providerRollback=undefined;providerTested=false;element('provider-confirm').hidden=true;element('provider-approve').checked=false;element('provider-publish').disabled=true;}
function providerFields(config,kind,title='',key=''){
 element('provider-key').value=key;element('provider-key').disabled=!!providerCurrent;element('provider-title').value=title;element('provider-kind').value=kind;
 element('provider-base').value=config.base_url;element('provider-secret').value=config.secret_ref??'';element('provider-auth').value=config.auth.scheme;
 element('provider-operations').value=JSON.stringify(config.operations,null,2);element('provider-timeout').value=config.limits.timeout_seconds;element('provider-size').value=config.limits.max_response_bytes;
 element('provider-reason').value='';element('provider-publish').textContent='Опубликовать подключение';element('provider-form').hidden=false;element('provider-validation').replaceChildren();element('provider-fixture').replaceChildren();invalidateProvider();providerDirty=false;
 element('provider-check').disabled=element('provider-test').disabled=!providerCurrent?.draft_version;
}
function providerConfig(){return {base_url:element('provider-base').value.trim(),secret_ref:element('provider-secret').value||null,auth:element('provider-auth').value==='header'?{scheme:'header',header:'X-Api-Key'}:{scheme:element('provider-auth').value},operations:JSON.parse(element('provider-operations').value),limits:{timeout_seconds:Number(element('provider-timeout').value),max_response_bytes:Number(element('provider-size').value)}};}
function providerCompactBalance(balance){
 if(!balance)return 'баланс: н/д';
 if(balance.state==='unsupported')return 'баланс: не поддерживается (н/д)';
 if((balance.state==='known'||balance.state==='stale')&&balance.amount!==null&&balance.amount!==undefined){
  const unit=balance.unit??balance.currency??'';
  const amountUnit=(String(balance.amount)+(unit?' '+unit:'')).trim();
  return balance.state==='stale'?amountUnit+' (устарел)':amountUnit;
 }
 return 'баланс: н/д';
}
async function loadProviders(append=false){
 const seq=++providerSequence;element('provider-status').textContent='Загрузка подключений…';
 try{const value=await adminRequest('/api/v1/admin/providers?limit=20'+(append&&providerCursor?'&cursor='+encodeURIComponent(providerCursor):''));if(seq!==providerSequence||!adminToken)return;
 providerTemplates=value.templates??providerTemplates;if(!append)element('provider-list').replaceChildren();
 const stateLabels={published:'Опубликовано',disabled:'Отключено',draft:'Черновик',archived:'В архиве'};
 for(const item of value.items){
  const displayName=item.display_name??item.title??item.provider_key;
  const bindingId=item.binding_id??item.provider_key;
  const stateLabel=stateLabels[item.state]??item.state;
  const catRev=item.catalog?.catalog_revision??item.catalog_revision;
  const observedAt=item.balance?.observed_at??item.catalog?.observed_at??item.updated_at??item.created_at;
  const parts=[displayName,'ID '+bindingId,stateLabel,'ревизия '+item.revision,providerCompactBalance(item.balance)];
  if(catRev!==undefined&&catRev!==null&&catRev!=='')parts.push('кат. рев. '+catRev);
  if(observedAt)parts.push(observedAt);
  const button=providerNode('button',parts.join(' · '));button.type='button';button.onclick=()=>void openProvider(bindingId);element('provider-list').append(button);
 }
 if(!append&&!value.items.length)element('provider-list').append(providerNode('p','Подключений пока нет.'));
 providerCursor=value.next_cursor;element('provider-more').hidden=!providerCursor;element('provider-status').textContent='Данные загружены. Публикация не включает платные задания.';
 }catch(error){if(seq===providerSequence)providerError(error);}
}
function providerAction(label,action){const button=providerNode('button',label);button.type='button';button.onclick=action;return button;}
function providerSecretSummary(dto,version){
 const secret=dto.secret;
 const ref=secret?secret.ref:(version?.config?.secret_ref??null);
 if(!ref)return 'не используется';
 if(secret&&typeof secret.available==='boolean')return ref+' · '+(secret.available?'Доступен на сервере':'Не задан на сервере')+' (значение скрыто)';
 return ref+' (значение скрыто)';
}
function providerModelText(model){
 let text=model.display_name+' · '+model.external_model_id;
 if(model.stable_model_id)text+=' · stable: '+model.stable_model_id;
 if(model.present_in_latest===false)text+=' (отсутствует в последнем обновлении)';
 return text;
}
function renderProviderDetail(dto,observations){
 const box=element('provider-detail');
 const displayName=dto.display_name??dto.title??dto.provider_key;
 const bindingId=dto.binding_id??dto.provider_key;
 const isArchived=dto.state==='archived'||dto.archived===true;
 if(isArchived&&element('provider-form'))element('provider-form').hidden=true;
 box.replaceChildren(providerNode('h2',displayName),providerNode('p','ID '+bindingId+' · '+dto.state+' · ревизия '+dto.revision));
 const v=dto.published??dto.draft;
 const createdAt=dto.created_at??v?.created_at;
 const updatedAt=dto.updated_at??v?.created_at;
 if(createdAt||updatedAt)box.append(providerNode('p','Создано: '+(createdAt??'н/д')+' · Обновлено: '+(updatedAt??'н/д')));
 box.append(providerNode('p',(v?v.template_kind+' · версия '+v.id+' · ':'')+'секрет: '+providerSecretSummary(dto,v)));
 box.append(providerNode('p','Live verification: не выполнялась. Генерация отключена.'));
 if(isArchived){
  const notice=providerNode('p','Подключение в архиве: новые задания запрещены, история и прошлые работы сохранены.');
  notice.className='notice';
  box.append(notice);
 }else{
  const actions=document.createElement('div');actions.className='actions';
  if(dto.published){
   actions.append(providerAction(dto.enabled?'Отключить подключение':'Включить подключение',()=>void providerCommand(dto.enabled?'disable':'enable')));
   for(const kind of ['catalog','balance'])actions.append(providerAction(kind==='catalog'?'Обновить каталог':'Обновить баланс',()=>void refreshProvider(kind)));
  }
  const archiveConfirm=document.createElement('div');archiveConfirm.id='provider-archive-confirm';archiveConfirm.hidden=true;
  const archiveLabel=document.createElement('label');
  const archiveApprove=document.createElement('input');archiveApprove.type='checkbox';archiveApprove.id='provider-archive-approve';
  archiveLabel.append(archiveApprove,document.createTextNode(' Подтверждаю архивирование: новые задания будут заблокированы, исторические работы и версии сохранятся'));
  const archiveHint=providerNode('small','Для подтверждения укажите причину изменения в поле выше.');archiveHint.className='muted';
  const archiveSubmit=providerAction('Подтвердить архивирование',()=>{if(!archiveApprove.checked)return;void providerCommand('archive');});
  archiveSubmit.id='provider-archive-submit';archiveSubmit.disabled=true;
  archiveApprove.onchange=()=>{archiveSubmit.disabled=!archiveApprove.checked;};
  archiveConfirm.append(archiveLabel,archiveHint,archiveSubmit);
  actions.append(providerAction('Архивировать подключение',()=>{archiveConfirm.hidden=false;archiveApprove.checked=false;archiveSubmit.disabled=true;archiveApprove.focus();}));
  box.append(actions,archiveConfirm);
 }
 box.append(providerNode('h3','Каталог моделей'));
 const cat=observations?.catalog;
 const catState=cat?.state??'unavailable';
 const catRev=cat?.catalog_revision??dto.catalog_revision;
 if(catRev!==undefined&&catRev!==null&&catRev!=='')box.append(providerNode('p','Ревизия каталога: '+catRev));
 const catStateLabels={known:'актуален',stale:'устарел',unsupported:'не поддерживается',unavailable:'недоступен'};
 const catStateLabel=catStateLabels[catState]??catState;
 if(catState==='unsupported'){
  box.append(providerNode('p',catStateLabel+' · н/д'));
 }else if(catState==='known'||catState==='stale'){
  box.append(providerNode('p',catStateLabel+(cat?.observed_at?' · '+cat.observed_at:'')));
  for(const m of cat.models??[])box.append(providerNode('p',providerModelText(m)));
 }else{
  box.append(providerNode('p',catStateLabel+' · н/д'+(cat?.error_code?' · '+cat.error_code:'')+(cat?.observed_at?' · '+cat.observed_at:'')));
  if(cat?.last_known){
   const lk=cat.last_known;
   box.append(providerNode('p','Последний известный каталог'+(lk.catalog_revision!==undefined&&lk.catalog_revision!==null?' (рев. '+lk.catalog_revision+')':'')+(lk.observed_at?' · '+lk.observed_at:'')+':'));
   for(const m of lk.models??[])box.append(providerNode('p',providerModelText(m)));
  }
 }
 box.append(providerNode('p','Обновление каталога не утверждает модели и цены автоматически; показана одна ограниченная страница.'));
 box.append(providerNode('h3','Баланс агрегатора'));
 const bal=observations?.balance;
 const balState=bal?.state??'unavailable';
 if(balState==='unsupported'){
  box.append(providerNode('p','Не поддерживается · н/д'));
 }else if((balState==='known'||balState==='stale')&&bal?.amount!==null&&bal?.amount!==undefined){
  const unit=bal.unit??bal.currency??'';
  const amountUnit=(String(bal.amount)+(unit?' '+unit:'')).trim();
  box.append(providerNode('p',amountUnit+' · '+(balState==='stale'?'устарел':'актуален')+(bal.observed_at?' · '+bal.observed_at:'')));
 }else{
  box.append(providerNode('p','Недоступен · н/д'+(bal?.error_code?' · '+bal.error_code:'')));
  if(bal?.last_known&&bal.last_known.amount!==null&&bal.last_known.amount!==undefined){
   const lkUnit=bal.last_known.unit??bal.last_known.currency??'';
   const lkAmountUnit=(String(bal.last_known.amount)+(lkUnit?' '+lkUnit:'')).trim();
   box.append(providerNode('p','Последнее известное значение: '+lkAmountUnit+(bal.last_known.observed_at?' ('+bal.last_known.observed_at+')':'')));
  }
 }
}
async function providerHistory(append=false){
 const seq=providerSequence,key=providerCurrent.provider_key;
 const h=await adminRequest('/api/v1/admin/providers/'+encodeURIComponent(key)+'/versions?limit=20'+(append&&providerHistoryCursor?'&cursor='+encodeURIComponent(providerHistoryCursor):''));
 if(seq!==providerSequence||!adminToken)return;
 const isArchived=providerCurrent?.state==='archived'||providerCurrent?.archived===true;
 const box=element('provider-history');if(!append)box.replaceChildren(providerNode('h2','История версий'));
 for(const v of h.items){const article=providerNode('article','Версия '+v.revision+' · '+v.state+' · '+v.created_at+' · '+v.reason);const detail=document.createElement('details');detail.append(providerNode('summary','Конфигурация и автор'));const pre=providerNode('pre',JSON.stringify(v,null,2));detail.append(pre);article.append(detail);if(!isArchived)article.append(providerAction('Подготовить откат к версии '+v.revision,()=>void prepareProviderRollback(v)));box.append(article);}
 if(!append){const audit=document.createElement('details');audit.append(providerNode('summary','Журнал изменений'));for(const event of h.audit??[])audit.append(providerNode('p',event.action+' · '+event.created_at+' · '+event.reason+' · автор '+event.actor_id));box.append(audit);}
 providerHistoryCursor=h.next_cursor;element('provider-history-more').hidden=!providerHistoryCursor;
}
async function openProvider(key){
 const seq=++providerSequence;invalidateProvider();element('provider-status').textContent='Загрузка версии…';
 try{const dto=await adminRequest('/api/v1/admin/providers/'+encodeURIComponent(key));const status=await adminRequest('/api/v1/admin/providers/'+encodeURIComponent(key)+'/status');if(seq!==providerSequence||!adminToken)return;
 providerCurrent=dto;const isArchived=dto.state==='archived'||dto.archived===true;const v=dto.draft??dto.published;if(v&&!isArchived)providerFields(v.config,v.template_kind,v.title??v.display_name,dto.provider_key);else element('provider-form').hidden=true;
 renderProviderDetail(dto,status);providerHistoryCursor=undefined;await providerHistory();if(seq!==providerSequence)return;element('provider-status').textContent=isArchived?'Подключение в архиве: новые задания запрещены, история и прошлые работы сохранены.':'Сохранённая версия загружена. Для изменения укажите причину и сохраните новую версию.';
 }catch(error){if(seq===providerSequence)providerError(error);}
}
async function providerCommand(action,extra={}){
 if(!providerCurrent||mutationPending||!adminToken)return;
 const reason=element('provider-reason').value.trim();if(!reason){element('provider-status').textContent='Укажите причину изменения.';return;}
 const seq=providerSequence,key=providerCurrent.provider_key;mutationPending=true;element('provider-status').textContent='Сохранение изменения…';
 try{const dto=await adminRequest(providerPath()+'/'+action,{method:'POST',headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({expected_revision:providerCurrent.revision,reason,...extra})});if(seq!==providerSequence||!adminToken)return;providerCurrent=dto;invalidateProvider();await loadProviders();await openProvider(key);if(!adminToken)return;element('provider-status').textContent='Изменение подтверждено сервером. Генерация не запускалась.';}
 catch(error){invalidateProvider();if(seq===providerSequence)providerError(error);}finally{mutationPending=false;}
}
async function refreshProvider(kind){
 if(!providerCurrent||mutationPending)return;const seq=providerSequence;mutationPending=true;element('provider-status').textContent='Ограниченный read-only запрос…';
 try{await adminRequest(providerPath()+'/'+(kind==='catalog'?'catalogue':kind)+'/refresh',{method:'POST',headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({expected_revision:providerCurrent.revision})});if(seq!==providerSequence||!adminToken)return;const status=await adminRequest(providerPath()+'/status');if(seq!==providerSequence||!adminToken)return;if(status?.provider)providerCurrent=status.provider;renderProviderDetail(providerCurrent,status);element('provider-status').textContent='Read-only проверка завершена. Недоступные данные показаны как н/д.';}
 catch(error){if(seq===providerSequence)providerError(error);}finally{mutationPending=false;}
}
element('provider-new').onclick=()=>{if(!Object.keys(providerTemplates).length)return;providerSequence++;providerCurrent=undefined;element('provider-detail').replaceChildren();element('provider-history').replaceChildren();providerFields(providerTemplates[element('provider-kind').value]??providerTemplates.sync_json,element('provider-kind').value);element('provider-key').focus();};
element('provider-kind').onchange=()=>{const config=providerTemplates[element('provider-kind').value];if(config){const key=element('provider-key').value,title=element('provider-title').value;providerFields(config,element('provider-kind').value,title,key);providerDirty=true;element('provider-check').disabled=element('provider-test').disabled=true;}};
element('provider-form').addEventListener('input',event=>{if(['provider-reason','provider-approve'].includes(event.target.id))return;providerDirty=true;invalidateProvider();element('provider-check').disabled=element('provider-test').disabled=true;});
element('provider-form').onsubmit=async event=>{
 event.preventDefault();if(mutationPending||!adminToken)return;const seq=providerSequence;mutationPending=true;element('provider-status').textContent='Сохранение черновика…';
 try{const data={title:element('provider-title').value.trim(),template_kind:element('provider-kind').value,config:providerConfig(),reason:element('provider-reason').value.trim(),expected_revision:providerCurrent?.revision??'0'};if(!providerCurrent)data.provider_key=element('provider-key').value.trim();const dto=await adminRequest(providerCurrent?providerPath()+'/draft':'/api/v1/admin/providers',{method:providerCurrent?'PUT':'POST',headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify(data)});if(seq!==providerSequence||!adminToken)return;providerCurrent=dto;providerDirty=false;invalidateProvider();element('provider-key').disabled=true;element('provider-check').disabled=element('provider-test').disabled=false;element('provider-status').textContent='Черновик сохранён. Версия '+dto.revision+'. Выполните проверку и fixture-тест.';}
 catch(error){if(seq===providerSequence)providerError(error);}finally{mutationPending=false;}
};
async function checkProvider(){
 if(!providerCurrent?.draft_version||providerDirty||mutationPending)return;const seq=providerSequence;mutationPending=true;invalidateProvider();element('provider-status').textContent='Проверка конфигурации…';
 try{const r=await adminRequest(providerPath()+'/preview',{method:'POST',body:JSON.stringify({draft_version:providerCurrent.draft_version,expected_revision:providerCurrent.revision})});if(seq!==providerSequence||!adminToken)return;providerPreview=r.preview;providerJSON(element('provider-validation'),r);element('provider-status').textContent='Конфигурация проверена. Предпросмотр не выполнял запрос к провайдеру.';}
 catch(error){if(seq===providerSequence)providerError(error);}finally{mutationPending=false;}
}
element('provider-check').onclick=()=>void checkProvider();
element('provider-test').onclick=async()=>{
 if(!providerCurrent?.draft_version||providerDirty||mutationPending)return;const seq=providerSequence;mutationPending=true;
 try{const r=await adminRequest(providerPath()+'/test',{method:'POST',headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({draft_version:providerCurrent.draft_version,expected_revision:providerCurrent.revision,fixture_id:providerCurrent.draft.template_kind})});if(seq!==providerSequence||!adminToken)return;providerTested=r.status==='passed'&&r.version_id===providerCurrent.draft_version;providerJSON(element('provider-fixture'),{notice:'Только синтетический fixture. Показанные модель и баланс не являются данными агрегатора.',...r});element('provider-confirm').hidden=!providerTested||!providerPreview;element('provider-approve').checked=false;element('provider-publish').disabled=true;element('provider-status').textContent='Синтетический fixture пройден. Сеть не использовалась; платных заданий: 0.';}
 catch(error){if(seq===providerSequence)providerError(error);}finally{mutationPending=false;}
};
async function prepareProviderRollback(version){
 if(!providerCurrent||mutationPending)return;const seq=providerSequence;mutationPending=true;invalidateProvider();
 try{const r=await adminRequest(providerPath()+'/preview',{method:'POST',body:JSON.stringify({draft_version:version.id,source_version:version.id,expected_revision:providerCurrent.revision})});if(seq!==providerSequence||!adminToken)return;providerPreview=r.preview;providerRollback=version.id;providerTested=true;providerDirty=false;providerJSON(element('provider-validation'),{notice:'Откат копирует выбранную версию. Сервер проверит сохранённый fixture при подтверждении.',source:version,published:r.published,request:r.request});element('provider-form').hidden=false;element('provider-confirm').hidden=false;element('provider-approve').checked=false;element('provider-publish').disabled=true;element('provider-publish').textContent='Опубликовать откат новой версией';element('provider-status').textContent='Проверьте выбранную версию отката и укажите причину. Непроверенная версия не будет опубликована.';}
 catch(error){if(seq===providerSequence)providerError(error);}finally{mutationPending=false;}
}
element('provider-approve').onchange=()=>{element('provider-publish').disabled=!element('provider-approve').checked||!providerPreview||!providerTested||providerDirty;};
element('provider-publish').onclick=()=>{if(!element('provider-approve').checked||!providerPreview||!providerTested||providerDirty)return;void providerCommand(providerRollback?'rollback':'publish',{preview_id:providerPreview.id??providerPreview.preview_id,fingerprint:providerPreview.fingerprint,...(providerRollback?{source_version:providerRollback}:{})});};
element('provider-reload').onclick=()=>void loadProviders();element('provider-more').onclick=()=>void loadProviders(true);element('provider-history-more').onclick=()=>void providerHistory(true).catch(providerError);
window.__r114AdminHost={adminRequest,element,isAuthenticated:()=>Boolean(adminToken),getToken:()=>adminToken,getRoute:()=>route,isMutationPending:()=>mutationPending,setMutationPending:value=>{mutationPending=Boolean(value);},navigateAdmin};
