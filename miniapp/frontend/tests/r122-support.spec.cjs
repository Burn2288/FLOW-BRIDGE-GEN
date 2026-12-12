/* Synthetic UI/HTTP only for R1-22 (A73, A78-A82 & U31-U34). Every request is intercepted; no real backend or external traffic. */
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');

const CSP = "default-src 'none'; script-src 'self' https://telegram.org; style-src 'self'; connect-src 'self'; img-src 'self' blob:";
const CLOSED_TEXT = 'Обращение закрыто. Ответ возможен после повторного открытия администратором';
const PNG_1X1 = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=',
  'base64',
);

function patchAdminHtmlIfNeeded(html) {
  let out = html;
  if (!out.includes('id="admin-settings"')) {
    out = out.replace(
      'data-route="legal" aria-describedby="settings-reason"',
      'data-route="settings" aria-describedby="settings-reason"',
    );
    out = out.replace(
      '<section id="admin-access"',
      '<section id="admin-settings" hidden></section><section id="admin-support-inbox" hidden></section><section id="admin-support-cooldown" hidden></section><section id="admin-report-bans" hidden></section><section id="admin-access"',
    );
  }
  if (!out.includes('r122-support-admin.js')) {
    out = out.replace(
      '<script src="/assets/shell.js"',
      '<script src="/assets/r122-support-admin.js" defer></script><script src="/assets/shell.js"',
    );
  }
  return out;
}

function patchAdminJsIfNeeded(js) {
  let out = js;
  if (!out.includes('R122SupportAdmin')) {
    out = out.replace(
      "legal:'home'",
      "settings:'home','support-inbox':'settings','support-cooldown':'settings','report-bans':'settings',legal:'settings'",
    );
    out = out.replace(
      "window.R119Gateways?.reset?.();",
      "window.R119Gateways?.reset?.();\n  window.R122SupportAdmin?.reset?.();",
    );
    out = out.replace(
      "'presets']",
      "'presets','settings','support-inbox','support-cooldown','report-bans']",
    );
    out = out.replace(
      "'presets']) element('admin-'+id)",
      "'presets','settings','support-inbox','support-cooldown','report-bans']) element('admin-'+id)",
    );
    out = out.replace(
      "if (target === 'presets') window.R119Gateways?.loadPresets?.();",
      "if (target === 'presets') window.R119Gateways?.loadPresets?.();\n  if (target === 'settings') window.R122SupportAdmin?.loadSettingsHub?.();\n  if (target === 'support-inbox') window.R122SupportAdmin?.loadInbox?.();\n  if (target === 'support-cooldown') window.R122SupportAdmin?.loadCooldown?.();\n  if (target === 'report-bans') window.R122SupportAdmin?.loadReportBans?.();",
    );
  }
  return out;
}

function patchIndexHtmlIfNeeded(html) {
  let out = html;
  if (!out.includes('r122-support-user.js')) {
    out = out.replace(
      '<script src="/assets/shell.js"',
      '<script src="/assets/r122-support-user.js" defer></script><script src="/assets/shell.js"',
    );
  }
  return out;
}

function patchAppJsIfNeeded(js) {
  let out = js;
  if (!out.includes('R122SupportUser')) {
    out = out.replace(
      'resetR119Topup();',
      'resetR119Topup();\n  window.R122SupportUser?.reset?.();',
    );
    out = out.replace(
      "if (activePanel === 'support') void showSupport();",
      "if (activePanel === 'support') { if (window.R122SupportUser) window.R122SupportUser.load(); else void showSupport(); }",
    );
    out = out.replace(
      "if (panel === 'support' && token) void showSupport();",
      "if (panel === 'support' && token) { if (window.R122SupportUser) window.R122SupportUser.load(); else void showSupport(); }",
    );
    out += "\nwindow.__r122UserHost = { getToken: () => token, isAuthenticated: () => Boolean(token && !accessFailure), getActivePanel: () => activePanel, clearAccess, offerConsent };\n";
  }
  return out;
}

async function runAdminTests(browser) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  page.on('console', msg => {
    if (msg.type() === 'error' && !/^Failed to load resource: the server responded with a status of (403|404|409|422)\b/.test(msg.text())) {
      errors.push('console.error: ' + msg.text());
    }
  });

  let denied = false;
  let nextFail = null;

  const ticketId1 = '00000000-0000-4000-8000-000000000011';
  const ticketId2 = '00000000-0000-4000-8000-000000000012';
  const attId1 = '00000000-0000-4000-8000-0000000000a1';
  const userId1 = '00000000-0000-4000-8000-000000000u01';

  const tickets = new Map([
    [ticketId1, {
      id: ticketId1,
      owner_id: userId1,
      telegram_id: 101,
      status: 'open',
      status_revision: '1',
      answered: false,
      created_at: '2026-12-05T12:00:00Z',
      last_message_preview: 'Не загружается результат',
      messages: [
        {
          id: '00000000-0000-4000-8000-000000000m01',
          author: 'owner',
          body: 'Не загружается результат',
          created_at: '2026-12-05T12:00:00Z',
          attachments: [{ id: attId1, mime_type: 'image/png', byte_size: PNG_1X1.length }],
        },
      ],
    }],
    [ticketId2, {
      id: ticketId2,
      owner_id: userId1,
      telegram_id: 101,
      status: 'closed',
      status_revision: '2',
      answered: true,
      created_at: '2026-12-05T10:00:00Z',
      closed_at: '2026-12-05T11:00:00Z',
      last_message_preview: 'Старый вопрос решён',
      messages: [
        { id: '00000000-0000-4000-8000-000000000m02', author: 'owner', body: 'Старый вопрос', created_at: '2026-12-05T10:00:00Z', attachments: [] },
        { id: '00000000-0000-4000-8000-000000000m03', author: 'operator', body: 'Старый вопрос решён', created_at: '2026-12-05T10:30:00Z', attachments: [] },
      ],
    }],
  ]);

  const policy = { cooldown_minutes: 5, cooldown_seconds: 300, revision: '1', updated_at: '2026-12-05T09:00:00Z' };
  const bans = new Map([
    [userId1, { user_id: userId1, telegram_id: 101, active: false, revision: '0', reason: '' }],
  ]);

  await page.route('**/*', async route => {
    const req = route.request();
    const u = new URL(req.url());
    const p = u.pathname;
    const method = req.method();

    if (u.hostname === 'telegram.org') {
      return route.fulfill({
        contentType: 'text/javascript',
        body: "window.Telegram={WebApp:{initData:'synthetic-r122-admin',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}",
      });
    }

    if (p.startsWith('/api/')) {
      if (p === '/api/v1/session') {
        return route.fulfill({ json: { data: { token: 'fixture-admin', scope: 'admin', user_id: 'admin-1' } } });
      }
      if (denied) {
        return route.fulfill({ status: 403, json: { error: { code: 'ADMIN_REQUIRED' } } });
      }
      if (nextFail) {
        const f = nextFail;
        nextFail = null;
        return route.fulfill({ status: f.status, json: { error: { code: f.code, message: f.message } } });
      }

      if (p === '/api/v1/admin/support' && method === 'GET') {
        const st = u.searchParams.get('status');
        const items = [...tickets.values()].filter(t => !st || t.status === st);
        return route.fulfill({ json: { data: { items, next_cursor: null } } });
      }

      const ticketDetailMatch = p.match(/^\/api\/v1\/admin\/support\/([^/]+)$/);
      if (ticketDetailMatch && method === 'GET') {
        const t = tickets.get(decodeURIComponent(ticketDetailMatch[1]));
        if (!t) return route.fulfill({ status: 404, json: { error: { code: 'NOT_FOUND' } } });
        return route.fulfill({ json: { data: t } });
      }

      const ticketStatusMatch = p.match(/^\/api\/v1\/admin\/support\/([^/]+)\/status$/);
      if (ticketStatusMatch && method === 'POST') {
        assert(req.headers()['idempotency-key'], 'status change requires Idempotency-Key');
        const t = tickets.get(decodeURIComponent(ticketStatusMatch[1]));
        const body = req.postDataJSON();
        assert.equal(body.expected_revision, t.status_revision);
        assert(body.reason && body.reason.trim().length > 0);
        t.status = body.status;
        t.status_revision = String(Number(t.status_revision) + 1);
        t.closed_at = body.status === 'closed' ? '2026-12-05T13:00:00Z' : null;
        return route.fulfill({ json: { data: t } });
      }

      if (p === '/api/v1/admin/support/reply' && method === 'POST') {
        assert(req.headers()['idempotency-key'], 'reply requires Idempotency-Key');
        const body = req.postDataJSON();
        const t = tickets.get(body.ticket_id);
        if (t.status === 'closed') {
          return route.fulfill({ status: 409, json: { error: { code: 'TICKET_CLOSED', message: 'Обращение закрыто' } } });
        }
        const msg = {
          id: '00000000-0000-4000-8000-' + crypto.randomUUID().slice(0, 12),
          author: 'operator',
          body: body.body,
          created_at: '2026-12-05T12:30:00Z',
          attachments: [],
        };
        t.messages.push(msg);
        t.answered = true;
        return route.fulfill({ status: 201, json: { data: msg } });
      }

      if (p === '/api/v1/support/attachments/' + attId1 && method === 'GET') {
        return route.fulfill({
          status: 200,
          contentType: 'image/png',
          headers: { 'X-Content-Type-Options': 'nosniff' },
          body: PNG_1X1,
        });
      }

      if (p === '/api/v1/admin/report-policy') {
        if (method === 'GET') return route.fulfill({ json: { data: policy } });
        if (method === 'PUT') {
          assert(req.headers()['idempotency-key'], 'PUT report-policy requires Idempotency-Key');
          const body = req.postDataJSON();
          assert.equal(body.expected_revision, policy.revision);
          assert(Number.isInteger(body.cooldown_minutes) && body.cooldown_minutes >= 0 && body.cooldown_minutes <= 1440);
          policy.cooldown_minutes = body.cooldown_minutes;
          policy.cooldown_seconds = body.cooldown_minutes * 60;
          policy.revision = String(Number(policy.revision) + 1);
          return route.fulfill({ json: { data: policy } });
        }
      }

      if (p === '/api/v1/admin/report-bans' && method === 'GET') {
        const search = u.searchParams.get('search');
        const items = [...bans.values()].filter(b => !search || String(b.telegram_id) === search);
        return route.fulfill({ json: { data: { items, next_cursor: null } } });
      }

      if (p === '/api/v1/admin/roster/lookup' && method === 'GET') {
        const tid = u.searchParams.get('telegram_id');
        const uname = u.searchParams.get('username');
        if (uname === '@ambig') {
          return route.fulfill({ status: 409, json: { error: { code: 'AMBIGUOUS_USERNAME' } } });
        }
        if (tid === '101' || uname === '@pilot101') {
          const b = bans.get(userId1);
          return route.fulfill({
            json: {
              data: {
                profile: {
                  user_id: userId1,
                  telegram_id: 101,
                  report_banned: b.active,
                  report_ban_revision: b.revision,
                },
              },
            },
          });
        }
        return route.fulfill({ json: { data: { profile: null } } });
      }

      const banActionMatch = p.match(/^\/api\/v1\/admin\/report-bans\/([^/]+)\/(ban|unban)$/);
      if (banActionMatch && method === 'POST') {
        assert(req.headers()['idempotency-key'], 'ban/unban requires Idempotency-Key');
        const uid = decodeURIComponent(banActionMatch[1]);
        const action = banActionMatch[2];
        const body = req.postDataJSON();
        const entry = bans.get(uid);
        assert.equal(body.expected_revision, entry.revision);
        entry.active = action === 'ban';
        entry.revision = String(Number(entry.revision) + 1);
        entry.reason = body.reason;
        return route.fulfill({ json: { data: { user_id: uid, active: entry.active, revision: entry.revision } } });
      }

      return route.fulfill({ status: 404, json: { error: { code: 'NOT_FOUND' } } });
    }

    const file = p === '/' ? 'admin.html' : p.replace('/assets/', '');
    if (!['admin.html', 'admin.js', 'r114-routing.js', 'r115-tariffs.js', 'r119-gateways.js', 'r122-support-admin.js', 'r118-referrals-admin.js', 'r120-manual-credit.js', 'r123-notifications.js', 'style.css', 'shell.js', 'legal-view.js'].includes(file)) {
      return route.abort();
    }
    let body = fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
    if (file === 'admin.html') body = patchAdminHtmlIfNeeded(body);
    if (file === 'admin.js') body = patchAdminJsIfNeeded(body);
    return route.fulfill({
      contentType: file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html',
      headers: { 'Content-Security-Policy': CSP },
      body,
    });
  });

  await page.goto('https://admin.flowgen.jcmir.ru/');
  await page.waitForFunction(() => document.querySelector('#admin-session-status').textContent.includes('Подключено'));

  // A73: General Settings Hub
  await page.click('[data-route="settings"]');
  await page.waitForSelector('#admin-settings:not([hidden])');
  for (const r of ['legal', 'support-inbox', 'support-cooldown', 'report-bans']) {
    assert(await page.locator(`#admin-settings [data-route="${r}"]`).isVisible(), `settings route ${r} visible`);
  }

  // A78 & A79: Support Inbox, attachment preview, reply, close/reopen
  await page.click('#admin-settings [data-route="support-inbox"]');
  await page.waitForFunction(() => document.querySelector('#r122-inbox-status-text').textContent.includes('Очередь обращений загружена'));
  assert.equal(await page.locator('#r122-inbox-list article').count(), 2);

  await page.selectOption('#r122-inbox-status', 'open');
  await page.waitForFunction(() => document.querySelectorAll('#r122-inbox-list article').length === 1);

  await page.click(`[data-action="open-ticket"][data-ticket-id="${ticketId1}"]`);
  await page.waitForSelector('#r122-ticket-card:not([hidden])');
  await page.click(`[data-attachment-id="${attId1}"]`);
  await page.waitForSelector('#r122-ticket-messages img[src^="blob:"]');

  await page.fill('#r122-reply-text', 'Проверяем ваш результат.');
  await page.click('#r122-reply-submit');
  await page.waitForFunction(() => document.querySelector('#r122-inbox-status-text').textContent.includes('Ответ оператора сохранён'));
  assert((await page.textContent('#r122-ticket-messages')).includes('Проверяем ваш результат.'));

  // Close ticket via explicit confirmation
  await page.click('#r122-ticket-toggle-status');
  await page.waitForSelector('#r122-ticket-status-confirm:not([hidden])');
  assert(await page.locator('#r122-ticket-status-submit').isDisabled());
  await page.fill('#r122-ticket-status-reason', 'Вопрос решён');
  await page.check('#r122-ticket-status-check');
  await page.click('#r122-ticket-status-submit');
  await page.waitForFunction(() => document.querySelector('#r122-inbox-status-text').textContent.includes('Статус обращения обновлён'));
  assert(await page.locator('#r122-reply-text').isDisabled(), 'reply disabled on closed ticket');
  assert(await page.locator('#r122-reply-submit').isDisabled());

  // Reopen ticket
  await page.click('#r122-ticket-toggle-status');
  await page.fill('#r122-ticket-status-reason', 'Требуется доп. проверка');
  await page.check('#r122-ticket-status-check');
  await page.click('#r122-ticket-status-submit');
  await page.waitForFunction(() => !document.querySelector('#r122-reply-text').disabled);

  for (const width of [320, 390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `inbox no overflow at ${width}`);
  }

  // A80: Cooldown policy preview, CAS save, 409 preservation
  await page.click('#admin-back');
  await page.click('#admin-settings [data-route="support-cooldown"]');
  await page.waitForFunction(() => document.querySelector('#r122-cooldown-status').textContent.includes('Политика cooldown загружена'));
  assert.equal(await page.inputValue('#r122-cooldown-minutes'), '5');

  await page.fill('#r122-cooldown-minutes', '15');
  await page.fill('#r122-cooldown-reason', 'Увеличить паузу');
  await page.click('#r122-cooldown-preview-btn');
  await page.waitForSelector('#r122-cooldown-preview-box:not([hidden])');
  assert(await page.locator('#r122-cooldown-save-btn').isDisabled());
  await page.check('#r122-cooldown-confirm-check');
  await page.click('#r122-cooldown-save-btn');
  await page.waitForFunction(() => document.querySelector('#r122-cooldown-status').textContent.includes('Cooldown обновлён: 15 мин.'));

  nextFail = { status: 409, code: 'STALE_REVISION', message: 'Ревизия устарела' };
  await page.fill('#r122-cooldown-minutes', '20');
  await page.fill('#r122-cooldown-reason', 'Keep me on 409');
  await page.click('#r122-cooldown-preview-btn');
  await page.check('#r122-cooldown-confirm-check');
  await page.click('#r122-cooldown-save-btn');
  await page.waitForFunction(() => document.querySelector('#r122-cooldown-status').textContent.includes('409'));
  assert.equal(await page.inputValue('#r122-cooldown-reason'), 'Keep me on 409');

  // A81 & A82: Report-ban lookup, ambiguity 409, explicit scope confirmation, ban & unban
  await page.click('#admin-back');
  await page.click('#admin-settings [data-route="report-bans"]');
  await page.waitForFunction(() => document.querySelector('#r122-bans-status').textContent.includes('Report-ban список загружен'));

  await page.fill('#r122-ban-lookup-query', '@ambig');
  await page.click('#r122-ban-lookup-btn');
  await page.waitForFunction(() => document.querySelector('#r122-bans-status').textContent.includes('AMBIGUOUS_USERNAME'));

  await page.fill('#r122-ban-lookup-query', '101');
  await page.click('#r122-ban-lookup-btn');
  await page.click('#r122-ban-lookup-result button');
  await page.waitForSelector('#r122-ban-confirm-panel:not([hidden])');
  const banSummary = await page.textContent('#r122-ban-confirm-details');
  assert(banSummary.includes('report_create'), 'explicit report_create scope shown');
  assert(await page.locator('#r122-ban-confirm-btn').isDisabled());
  await page.fill('#r122-ban-reason', 'Спам однотипными тикетами');
  await page.check('#r122-ban-confirm-check');
  await page.click('#r122-ban-confirm-btn');
  await page.waitForFunction(() => document.querySelector('#r122-bans-status').textContent.includes('Ограничение report_create установлено'));

  await page.click(`[data-action="unban-report"][data-user-id="${userId1}"]`);
  await page.fill('#r122-ban-reason', 'Снятие ограничения');
  await page.check('#r122-ban-confirm-check');
  await page.click('#r122-ban-confirm-btn');
  await page.waitForFunction(() => document.querySelector('#r122-bans-status').textContent.includes('Ограничение report_create снято'));

  for (const width of [320, 390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `bans no overflow at ${width}`);
  }

  // 403 revocation cleanup
  denied = true;
  await page.click('#r122-bans-reload');
  await page.waitForFunction(() => document.querySelector('#admin-session-status').textContent.includes('отозван'));
  assert.equal(await page.textContent('#r122-bans-list'), '');
  assert.equal(await page.textContent('#r122-inbox-list'), '');
  assert.deepEqual(errors, []);
  await context.close();
}

async function runUserTests(browser) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  page.on('console', msg => {
    if (msg.type() === 'error' && !/^Failed to load resource: the server responded with a status of (403|404|409|413|415|422|429)\b/.test(msg.text())) {
      errors.push('console.error: ' + msg.text());
    }
  });

  const openTicketId = '00000000-0000-4000-8000-000000000u11';
  const closedTicketId = '00000000-0000-4000-8000-000000000u12';
  const attId = '00000000-0000-4000-8000-000000000ua1';
  let createMode = 'ok'; // 'ok' | 'cooldown' | 'banned'
  let nextReplyClosed = false;
  let uploadFailStatus = null;

  const userTickets = new Map([
    [openTicketId, {
      id: openTicketId,
      status: 'open',
      answered: true,
      created_at: '2026-12-05T11:00:00Z',
      messages: [
        { id: 'm1', author: 'owner', body: 'Первое сообщение', created_at: '2026-12-05T11:00:00Z', attachments: [{ id: attId, mime_type: 'image/png', byte_size: PNG_1X1.length }] },
        { id: 'm2', author: 'operator', body: 'Уточните детали', created_at: '2026-12-05T11:10:00Z', attachments: [] },
      ],
    }],
    [closedTicketId, {
      id: closedTicketId,
      status: 'closed',
      answered: true,
      created_at: '2026-12-05T09:00:00Z',
      messages: [
        { id: 'm3', author: 'owner', body: 'Закрытый вопрос', created_at: '2026-12-05T09:00:00Z', attachments: [] },
      ],
    }],
  ]);

  await page.route('**/*', async route => {
    const req = route.request();
    const u = new URL(req.url());
    const p = u.pathname;
    const method = req.method();

    if (u.hostname === 'telegram.org') {
      return route.fulfill({
        contentType: 'text/javascript',
        body: "window.Telegram={WebApp:{initData:'synthetic-r122-user',ready(){},isVersionAtLeast(){return false;},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}",
      });
    }

    if (p.startsWith('/api/')) {
      if (p === '/api/v1/session') return route.fulfill({ json: { token: 'user-tok' } });
      if (p === '/api/v1/wallet') return route.fulfill({ json: { available: 50, reserved: 0 } });
      if (p === '/api/v1/catalogue') return route.fulfill({ json: { models: [], availability: {} } });
      if (p === '/api/v1/settings') return route.fulfill({ json: { theme: 'dark' } });
      if (p === '/api/v1/works') return route.fulfill({ json: { works: [] } });
      if (p === '/api/v1/jobs') return route.fulfill({ json: { jobs: [] } });

      if (p === '/api/v1/uploads' && method === 'POST') {
        if (uploadFailStatus) {
          const st = uploadFailStatus;
          uploadFailStatus = null;
          return route.fulfill({ status: st, json: { error: { code: st === 413 ? 'UPLOAD_TOO_LARGE' : 'UNSUPPORTED_MEDIA_TYPE' } } });
        }
        return route.fulfill({ status: 201, json: { data: { id: attId, mime: 'image/png', size: PNG_1X1.length } } });
      }

      if (p === '/api/v1/support' && method === 'GET') {
        return route.fulfill({ json: { data: { items: [...userTickets.values()], next_cursor: null } } });
      }

      if (p === '/api/v1/support' && method === 'POST') {
        assert(req.headers()['idempotency-key'], 'POST /api/v1/support requires Idempotency-Key');
        if (createMode === 'cooldown') {
          return route.fulfill({
            status: 429,
            headers: { 'Retry-After': '42' },
            json: { error: { code: 'REPORT_COOLDOWN', remaining_seconds: 42, message: 'Повторное обращение пока недоступно' } },
          });
        }
        if (createMode === 'banned') {
          return route.fulfill({
            status: 403,
            json: { error: { code: 'REPORT_BANNED', message: 'Создание новых обращений ограничено (report_create).' } },
          });
        }
        const body = req.postDataJSON();
        const newId = '00000000-0000-4000-8000-' + crypto.randomUUID().slice(0, 12);
        const created = {
          id: newId,
          status: 'open',
          answered: false,
          created_at: '2026-12-05T13:00:00Z',
          messages: [{ id: 'm-new', author: 'owner', body: body.body, created_at: '2026-12-05T13:00:00Z', attachments: (body.attachment_ids || []).map(id => ({ id, mime_type: 'image/png', byte_size: PNG_1X1.length })) }],
        };
        userTickets.set(newId, created);
        return route.fulfill({ status: 201, json: { data: created } });
      }

      const detailMatch = p.match(/^\/api\/v1\/support\/([^/]+)$/);
      if (detailMatch && method === 'GET') {
        const t = userTickets.get(decodeURIComponent(detailMatch[1]));
        if (!t) return route.fulfill({ status: 404, json: { error: { code: 'NOT_FOUND' } } });
        return route.fulfill({ json: { data: t } });
      }

      const replyMatch = p.match(/^\/api\/v1\/support\/([^/]+)\/messages$/);
      if (replyMatch && method === 'POST') {
        const t = userTickets.get(decodeURIComponent(replyMatch[1]));
        if (t.status === 'closed' || nextReplyClosed) {
          nextReplyClosed = false;
          t.status = 'closed';
          return route.fulfill({ status: 409, json: { error: { code: 'TICKET_CLOSED', message: CLOSED_TEXT } } });
        }
        const body = req.postDataJSON();
        const msg = { id: 'm-rep-' + crypto.randomUUID().slice(0, 6), author: 'owner', body: body.body, created_at: '2026-12-05T13:10:00Z', attachments: [] };
        t.messages.push(msg);
        return route.fulfill({ status: 201, json: { data: msg } });
      }

      if (p === '/api/v1/support/attachments/' + attId && method === 'GET') {
        return route.fulfill({ status: 200, contentType: 'image/png', body: PNG_1X1 });
      }

      return route.fulfill({ status: 404, json: { error: { code: 'NOT_FOUND' } } });
    }

    const file = p === '/' ? 'index.html' : p.replace('/assets/', '');
    if (!['index.html', 'app.js', 'r122-support-user.js', 'r117-studios-user.js', 'r118-referrals-user.js', 'r124-user-sections.js', 'style.css', 'shell.js', 'legal-view.js'].includes(file)) {
      return route.abort();
    }
    let body = fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
    if (file === 'index.html') body = patchIndexHtmlIfNeeded(body);
    if (file === 'app.js') body = patchAppJsIfNeeded(body);
    return route.fulfill({
      contentType: file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html',
      headers: { 'Content-Security-Policy': CSP },
      body,
    });
  });

  await page.goto('https://flowgen.jcmir.ru/');
  await page.waitForFunction(() => document.querySelector('#status').textContent === 'Подключено');

  // Open U31 Support Hub & U33 List
  await page.click('.fb-bottom-nav [data-nav-panel=support]');
  await page.waitForSelector('#r122-user-policy-banner');
  await page.waitForFunction(() => document.querySelectorAll('#owner-support-list li').length === 2);
  assert.equal(await page.locator('#owner-support-list li').count(), 2);

  // U32: Upload PNG attachment, handle 413 without losing draft, then create ticket
  await page.fill('#owner-support-text', 'Новое обращение с фото');
  uploadFailStatus = 413;
  await page.setInputFiles('#r122-user-file-input', { name: 'big.png', mimeType: 'image/png', buffer: PNG_1X1 });
  await page.waitForFunction(() => document.querySelector('#support-status').textContent.includes('превышает'));
  assert.equal(await page.inputValue('#owner-support-text'), 'Новое обращение с фото');

  await page.setInputFiles('#r122-user-file-input', { name: 'ok.png', mimeType: 'image/png', buffer: PNG_1X1 });
  await page.waitForSelector('#r122-user-staged-files li');
  await page.click('#owner-support-create');
  await page.waitForFunction(() => document.querySelector('#support-status').textContent.includes('Обращение отправлено'));
  assert.equal(await page.locator('#owner-support-list li').count(), 3);

  // U31: 429 REPORT_COOLDOWN shows remaining seconds without clearing session
  createMode = 'cooldown';
  await page.fill('#owner-support-text', 'Повтор сразу');
  await page.click('#owner-support-create');
  await page.waitForFunction(() => document.querySelector('#r122-user-policy-banner').textContent.includes('42 сек.'));
  assert.equal(await page.textContent('#status'), 'Подключено');

  // U31: 403 REPORT_BANNED explains report_create scope, keeps history & open replies
  createMode = 'banned';
  await page.click('#owner-support-create');
  await page.waitForFunction(() => document.querySelector('#r122-user-policy-banner').textContent.includes('report_create'));
  assert.equal(await page.textContent('#status'), 'Подключено');
  assert.equal(await page.locator('#owner-support-list li').count(), 3);

  // U34: Open ticket detail + attachment preview + reply allowed even while report_banned!
  await page.click(`#owner-support-list [data-ticket-id="${openTicketId}"]`);
  await page.waitForSelector('#r122-user-detail-card:not([hidden])');
  await page.click(`#owner-support-history [data-attachment-id="${attId}"]`);
  await page.waitForSelector('#owner-support-history img[src^="blob:"]');

  await page.fill('#r122-user-reply-text', 'Ответ пользователя при report-ban');
  await page.click('#r122-user-reply-submit');
  await page.waitForFunction(() => document.querySelector('#owner-support-history').textContent.includes('Ответ пользователя при report-ban'));

  // 409 TICKET_CLOSED disables composer with exact text
  nextReplyClosed = true;
  await page.fill('#r122-user-reply-text', 'Попытка в закрытый тикет');
  await page.click('#r122-user-reply-submit');
  await page.waitForFunction(() => document.querySelector('#r122-user-reply-submit').disabled === true);
  assert((await page.textContent('#r122-user-closed-notice')).includes(CLOSED_TEXT));

  // Closed ticket in list also opens with disabled composer
  await page.click(`#owner-support-list [data-ticket-id="${closedTicketId}"]`);
  await page.waitForSelector('#r122-user-closed-notice:not([hidden])');
  assert(await page.locator('#r122-user-reply-text').isDisabled());
  assert(await page.locator('#r122-user-reply-submit').isDisabled());

  for (const width of [320, 390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `support no overflow at ${width}`);
  }

  assert.deepEqual(errors, []);
  await context.close();
}

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROMIUM_PATH,
    args: ['--no-sandbox'],
  });
  try {
    await runAdminTests(browser);
    await runUserTests(browser);
    console.log('R122 synthetic UI PASS: Admin A73/A78-A82 + User U31-U34 (attachments, cooldown 429, report_create 403 scope, open reply under ban, closed 409 disable, 320/390/1280 responsive, 0 console/page errors)');
  } finally {
    await browser.close();
  }
})().catch(e => {
  console.error(e);
  process.exit(1);
});
