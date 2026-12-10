/* R1-18: User Referral Hub (U27), Link Guard (U28), Unified V1+V2 History (U29), Terms & Exclusions (U30). */
'use strict';
(() => {
  const ACCOUNT_DENIED_CODES = new Set(['AUTH_REQUIRED', 'SESSION_EXPIRED', 'ADMISSION_DENIED', 'ADMISSION_REVOKED', 'CONSENT_REQUIRED']);

  const TRIGGER_DESCRIPTIONS = {
    CAPTURE_V1: 'CAPTURE_V1 — вознаграждение начисляется при подтверждённом списании за генерацию (учёт V1).',
    TOPUP_V2: 'TOPUP_V2 — вознаграждение начисляется при подтверждённом реальном пополнении баланса приглашённого (учёт V2).',
  };

  const EVENT_LABELS = {
    referral_reward: 'Начисление (V1)',
    referral_topup_reward: 'Начисление за пополнение (V2)',
    referral_reversal: 'Сторно (V1)',
    referral_topup_reversal: 'Сторно при возврате пополнения (V2)',
    referral_debt_repay: 'Погашение долга (V1)',
    referral_topup_debt_repay: 'Погашение долга (V2)',
    referral_restoration_repay: 'Погашение долга при возврате',
  };

  let customHost = null;
  let mountContainer = null;
  let mounted = false;
  let loadSeq = 0;
  let financeSeq = 0;
  let financePage = 0;
  let currentCursor = null;
  let nextCursor = null;
  const cursorHistory = [];

  const el = id => document.getElementById(id);

  function host() {
    return customHost || window.__r122UserHost || null;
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

  function formatBpsPercent(bps) {
    if (bps === null || bps === undefined || bps === '') return null;
    const raw = String(bps).trim();
    if (!/^\d+$/.test(raw)) return null;
    const padded = raw.padStart(3, '0');
    const whole = padded.slice(0, -2);
    const frac = padded.slice(-2);
    return `${whole}.${frac}% (${raw} bps)`;
  }

  async function apiRequest(path) {
    const h = host();
    if (h && typeof h.request === 'function') {
      const res = await h.request(path);
      const raw = typeof res?.json === 'function' ? await res.json() : res;
      return raw?.data ?? raw;
    }
    if (!isAuthed()) throw Error('Откройте приложение заново из Telegram.');
    const tok = readToken();
    let response;
    try {
      response = await fetch(path, {
        headers: {
          'X-Contract-Version': 'r1',
          'X-Request-ID': crypto.randomUUID(),
          ...(tok ? { Authorization: 'Bearer ' + tok } : {}),
        },
      });
    } catch (error) {
      if (!(error instanceof TypeError)) throw error;
      throw Object.assign(Error('Нет связи с сервером. Проверьте подключение.'), { networkError: true });
    }
    const rawText = await response.text();
    let body = null;
    if (rawText) {
      try { body = JSON.parse(rawText); } catch { body = null; }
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
    const code = body?.error?.code ?? body?.code;
    if (response.status === 401 || (response.status === 403 && ACCOUNT_DENIED_CODES.has(code))) {
      const err = Object.assign(Error(response.status === 401
        ? 'Откройте приложение заново из Telegram.'
        : 'Откройте бот и проверьте доступ к аккаунту.'), { status: response.status, code });
      h?.clearAccess?.(err);
      throw err;
    }
    if (!response.ok) {
      throw Object.assign(Error(body?.error?.message || 'Не удалось получить данные.'), { status: response.status, code });
    }
    return body?.data ?? body;
  }

  function ensureMounted(container) {
    const sec = container || mountContainer || el('referral');
    if (!sec) return null;
    if (mounted && el('r118-user-policy-box')) return sec;
    mounted = true;
    mountContainer = sec;

    const card = sec.querySelector('article.card') || sec;
    card.classList.add('fb-referral-hub');

    // Insert missing link notice right after #referral-link without altering #referral-link itself
    if (!el('r118-user-link-unavailable')) {
      const linkEl = el('referral-link');
      const unavail = node('p', '', 'notice');
      unavail.id = 'r118-user-link-unavailable';
      unavail.hidden = true;
      if (linkEl && linkEl.parentNode) {
        linkEl.parentNode.insertBefore(unavail, linkEl.nextSibling);
      } else {
        card.append(unavail);
      }
    }

    // Policy & Terms summary (U27 & U30) + Separate Balances (U27)
    if (!el('r118-user-policy-box')) {
      const policyBox = node('div', undefined, 'r114-subpanel fb-card fb-referral-policy');
      policyBox.id = 'r118-user-policy-box';
      const balBox = node('div', undefined, 'r114-subpanel fb-card fb-referral-balances');
      balBox.id = 'r118-user-balances-box';

      const anchor = el('load-referral-finances');
      if (anchor && anchor.parentNode === card) {
        card.insertBefore(policyBox, anchor);
        card.insertBefore(balBox, anchor);
      } else {
        card.append(policyBox, balBox);
      }
    }

    const loadBtn = el('load-referral-finances');
    if (loadBtn) loadBtn.onclick = () => void loadFinances({ resetPaging: true });
    const prevBtn = el('referral-finances-prev');
    if (prevBtn) prevBtn.onclick = () => void goPrevPage();
    const nextBtn = el('referral-finances-next');
    if (nextBtn) nextBtn.onclick = () => void goNextPage();
    const retryBtn = el('retry-referral');
    if (retryBtn) retryBtn.onclick = () => void load();

    const copyBtn = el('copy-referral');
    if (copyBtn) {
      copyBtn.onclick = async () => {
        const result = el('referral-copy-status');
        try {
          const linkVal = el('referral-link')?.textContent || '';
          const codeVal = el('referral-code')?.textContent || '';
          await navigator.clipboard.writeText(linkVal || codeVal);
          if (result) result.textContent = linkVal ? 'Ссылка скопирована.' : 'Код скопирован.';
        } catch {
          if (result) result.textContent = 'Не удалось скопировать. Выделите ссылку или код вручную.';
        }
      };
    }

    return sec;
  }

  function renderReferralSummary(info) {
    const codeEl = el('referral-code');
    if (codeEl) codeEl.textContent = info.code ?? 'н/д';

    const link = info.link ?? info.invite_url ?? null;
    const linkEl = el('referral-link');
    const unavailEl = el('r118-user-link-unavailable');
    const copyEl = el('copy-referral');

    if (link) {
      if (linkEl) {
        linkEl.textContent = link;
        linkEl.hidden = false;
      }
      if (unavailEl) {
        unavailEl.textContent = '';
        unavailEl.hidden = true;
      }
      if (copyEl) {
        copyEl.textContent = 'Скопировать ссылку';
        copyEl.disabled = false;
      }
    } else {
      if (linkEl) {
        linkEl.textContent = '';
        linkEl.hidden = true;
      }
      if (unavailEl) {
        unavailEl.textContent = 'Ссылка недоступна: username бота не настроен';
        unavailEl.hidden = false;
      }
      if (copyEl) {
        copyEl.textContent = 'Скопировать код';
        copyEl.disabled = !info.code;
      }
    }

    const referrerEl = el('referrer-status');
    if (referrerEl) {
      const hasRef = info.has_referrer ?? Boolean(info.attribution);
      referrerEl.textContent = hasRef ? 'Вы зарегистрировались по приглашению.' : 'Вы зарегистрировались без приглашения.';
    }

    // U27 & U30 policy block
    const policyBox = el('r118-user-policy-box');
    if (policyBox) {
      policyBox.replaceChildren(node('h2', 'Условия реферальной программы'));
      const pol = info.policy ?? {};
      const triggerMode = info.trigger_mode ?? pol.trigger_mode ?? pol.trigger ?? null;
      const policyVer = info.policy_version ?? pol.version ?? null;
      const policyRev = info.policy_revision ?? pol.revision ?? null;
      const rateBps = info.rate_bps ?? pol.rate_bps ?? null;
      const cutoffAt = info.cutoff_activated_at ?? pol.cutoff_activated_at ?? null;
      const rateText = formatBpsPercent(rateBps);

      policyBox.append(
        node('p', triggerMode
          ? (TRIGGER_DESCRIPTIONS[triggerMode] ?? `Режим начисления: ${triggerMode}`)
          : 'Режим начисления не определён (н/д).'),
        node('p', `Версия политики: ${policyVer ?? 'н/д'}${policyRev !== null && policyRev !== undefined ? ` (рев. ${policyRev})` : ''} · Ставка: ${rateText ?? 'ставка не задана (н/д)'}`),
      );
      if (cutoffAt) {
        policyBox.append(node('p', `Дата начала действия TOPUP_V2 (cutoff): ${cutoffAt}`, 'muted'));
      }
      policyBox.append(
        node(
          'p',
          info.conditions || 'Исключения: тестовые, демо, ручные и промо-начисления, а также саморефералы не участвуют. Возвраты корректируют только реферальный баланс и реферальный долг (купленные средства не затрагиваются).',
          'muted',
        ),
      );
    }

    // U27 separate balances block (exact strings, never Number())
    const balBox = el('r118-user-balances-box');
    if (balBox) {
      balBox.replaceChildren(node('h2', 'Сводка по начислениям и долгу'));
      const totals = info.totals ?? {};
      const invited = info.invited_count ?? info.invitee_count ?? totals.invited_count ?? null;
      const availRef = info.available_referral ?? info.available ?? totals.available_referral ?? null;
      const refDebt = info.referral_debt ?? info.debt ?? totals.debt_units ?? null;
      const earnedV1 = info.total_earned_v1 ?? totals.earned_v1 ?? null;
      const earnedV2 = info.total_earned_v2 ?? totals.earned_v2 ?? totals.reward_units ?? null;
      const reversedV2 = info.total_reversed_v2 ?? totals.reversed_v2 ?? null;
      const unit = info.unit ?? totals.unit ?? 'darkflow_token';

      balBox.append(
        node('p', `Приглашено пользователей: ${invited !== null && invited !== undefined ? String(invited) : 'н/д'}`),
        node('p', `Доступный реферальный баланс: ${availRef !== null && availRef !== undefined ? `${String(availRef)} ${unit}` : 'н/д'}`),
        node('p', `Долг по реферальным корректировкам: ${refDebt !== null && refDebt !== undefined ? `${String(refDebt)} ${unit}` : 'н/д'} (погашается только за счёт будущих реферальных начислений, отдельно от основного купленного баланса)`),
      );
      if (earnedV1 !== null && earnedV1 !== undefined || earnedV2 !== null && earnedV2 !== undefined) {
        balBox.append(
          node('p', `Всего начислено · V1: ${earnedV1 ?? '0'} · V2: ${earnedV2 ?? '0'}${reversedV2 !== null && reversedV2 !== undefined ? ` · Сторнировано V2: ${reversedV2}` : ''}`, 'muted'),
        );
      }
    }
  }

  async function load(container) {
    ensureMounted(container);
    if (!isAuthed()) return;
    const seq = ++loadSeq;
    const status = el('referral-status');
    const retry = el('retry-referral');
    if (status) status.textContent = 'Загружаем код приглашения…';
    if (retry) {
      retry.hidden = true;
      retry.disabled = true;
    }
    try {
      const info = await apiRequest('/api/v1/referral');
      if (seq !== loadSeq || !isAuthed()) return;
      renderReferralSummary(info);
      if (status) status.textContent = '';
      await loadFinances({ resetPaging: true });
    } catch (error) {
      if (seq !== loadSeq) return;
      if (status) status.textContent = `Не удалось загрузить приглашения. ${error.message}`;
      if (retry) {
        retry.hidden = false;
        retry.disabled = !isAuthed();
      }
    }
  }

  function renderHistoryItem(item) {
    const row = document.createElement('li');
    row.className = 'fb-ref-item';
    const kind = item.kind ?? 'referral_event';
    const label = EVENT_LABELS[kind] ?? kind;
    const amountStr = String(item.amount ?? '0');
    const unit = item.unit ? ` ${item.unit}` : '';
    const src = item.source_id ? ` · источник: ${item.source_id}` : '';
    const ver = item.policy_version ? ` · политика: ${item.policy_version}` : '';
    const trig = item.trigger_mode ? ` (${item.trigger_mode})` : '';
    const rate = item.rate_bps !== undefined && item.rate_bps !== null ? ` · ставка: ${item.rate_bps} bps` : '';
    const debt = item.debt_added !== undefined && item.debt_added !== null && String(item.debt_added) !== '0'
      ? ` · Долг +${String(item.debt_added)}`
      : '';
    const at = item.created_at ?? item.at ?? '';
    const atText = at ? ` · ${at}` : '';
    row.textContent = `${label}: ${amountStr}${unit}${debt}${src}${ver}${trig}${rate}${atText}`;
    return row;
  }

  async function loadFinances({ resetPaging = false, useCursor = null } = {}) {
    if (!isAuthed()) return;
    const seq = ++financeSeq;
    const status = el('referral-finances-status');
    const summary = el('referral-finances-summary');
    const history = el('referral-finances-history');
    const prev = el('referral-finances-prev');
    const next = el('referral-finances-next');

    if (resetPaging) {
      financePage = 0;
      currentCursor = null;
      nextCursor = null;
      cursorHistory.length = 0;
    }

    if (summary) summary.textContent = '';
    if (history) history.replaceChildren();
    if (prev) prev.hidden = true;
    if (next) next.hidden = true;
    if (status) status.textContent = 'Загружаем начисления…';

    try {
      const qs = new URLSearchParams({ limit: '10' });
      if (useCursor) {
        qs.set('cursor', useCursor);
      } else {
        qs.set('page', String(financePage));
      }
      const data = await apiRequest('/api/v1/referral/finances?' + qs);
      if (seq !== financeSeq || !isAuthed()) return;

      const items = data.items ?? data.history ?? [];
      nextCursor = data.next_cursor ?? null;

      if (summary) {
        const inv = data.invitee_count ?? data.invited_count ?? 'н/д';
        const avail = data.available_referral ?? data.available ?? 'н/д';
        const tot = data.total_rewards ?? data.total_earned_v2 ?? 'н/д';
        const debt = data.referral_debt ?? data.debt ?? '0';
        const pVer = data.policy_version ?? 'н/д';
        summary.textContent = `Приглашено: ${String(inv)} · Доступно: ${String(avail)} · Начислено: ${String(tot)} · Долг: ${String(debt)} · ${pVer}`;
      }
      if (history) {
        for (const item of items) history.append(renderHistoryItem(item));
      }
      if (status) status.textContent = items.length ? '' : 'На этой странице нет операций.';

      const hasPrev = cursorHistory.length > 0 || financePage > 0;
      const hasNext = Boolean(nextCursor) || Boolean(data.has_more);
      if (prev) prev.hidden = !hasPrev;
      if (next) next.hidden = !hasNext;
    } catch {
      if (seq === financeSeq && isAuthed() && status) {
        status.textContent = 'Не удалось загрузить начисления. Повторите запрос.';
      }
    }
  }

  async function goNextPage() {
    if (nextCursor) {
      cursorHistory.push(currentCursor);
      currentCursor = nextCursor;
      financePage += 1;
      await loadFinances({ useCursor: currentCursor });
    } else {
      financePage += 1;
      await loadFinances();
    }
  }

  async function goPrevPage() {
    if (cursorHistory.length > 0) {
      currentCursor = cursorHistory.pop();
      financePage = Math.max(0, financePage - 1);
      await loadFinances({ useCursor: currentCursor });
    } else if (financePage > 0) {
      financePage -= 1;
      await loadFinances();
    }
  }

  function init(opts = {}) {
    if (opts && Object.keys(opts).length) customHost = opts;
    if (opts?.mountNode) mountContainer = opts.mountNode;
    ensureMounted(mountContainer);
  }

  function mount(container) {
    mountContainer = container;
    ensureMounted(container);
  }

  function reset() {
    loadSeq++;
    financeSeq++;
    financePage = 0;
    currentCursor = null;
    nextCursor = null;
    cursorHistory.length = 0;
    if (el('referral-code')) el('referral-code').textContent = '';
    if (el('referral-link')) {
      el('referral-link').textContent = '';
      el('referral-link').hidden = true;
    }
    if (el('r118-user-link-unavailable')) {
      el('r118-user-link-unavailable').textContent = '';
      el('r118-user-link-unavailable').hidden = true;
    }
    if (el('referrer-status')) el('referrer-status').textContent = '';
    if (el('referral-status')) el('referral-status').textContent = '';
    if (el('referral-copy-status')) el('referral-copy-status').textContent = '';
    if (el('referral-finances-status')) el('referral-finances-status').textContent = '';
    if (el('referral-finances-summary')) el('referral-finances-summary').textContent = '';
    if (el('referral-finances-history')) el('referral-finances-history').replaceChildren();
    if (el('r118-user-policy-box')) el('r118-user-policy-box').replaceChildren();
    if (el('r118-user-balances-box')) el('r118-user-balances-box').replaceChildren();
    if (el('copy-referral')) el('copy-referral').disabled = true;
  }

  window.R118ReferralsUser = {
    init,
    mount,
    load,
    reset,
  };
})();
