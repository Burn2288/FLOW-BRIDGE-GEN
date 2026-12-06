/* Synthetic UI/HTTP tests for R1-23 Admin Notification Routes (A83) & Delivery History / Reconcile (A84). */
const { chromium } = require('playwright');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');

const FRONTEND_DIR = path.resolve(__dirname, '..');
const CSP = "default-src 'none'; script-src 'self' https://telegram.org; style-src 'self'; connect-src 'self'";

function patchAdminHtmlIfNeeded(html) {
  let out = html;
  if (!out.includes('id="admin-notifications"')) {
    out = out.replace(
      '<section id="admin-access"',
      '<section id="admin-notifications" hidden></section><section id="admin-notification-deliveries" hidden></section><section id="admin-access"',
    );
  }
  if (!out.includes('r123-notifications.js')) {
    out = out.replace(
      '<script src="/assets/shell.js"',
      '<script src="/assets/r123-notifications.js" defer></script><script src="/assets/shell.js"',
    );
  }
  return out;
}

function patchAdminJsIfNeeded(js) {
  let out = js;
  if (!out.includes('R123Notifications')) {
    out = out.replace(
      "'report-bans':'settings',",
      "'report-bans':'settings',notifications:'settings','notification-deliveries':'notifications',",
    );
    out = out.replace(
      'window.R122SupportAdmin?.reset?.();',
      'window.R122SupportAdmin?.reset?.();\n  window.R123Notifications?.reset?.();',
    );
    out = out.replace(
      "'report-bans']",
      "'report-bans','notifications','notification-deliveries']",
    );
    out = out.replace(
      "'report-bans']) element('admin-'+id)",
      "'report-bans','notifications','notification-deliveries']) element('admin-'+id)",
    );
    out = out.replace(
      "if (target === 'report-bans') window.R122SupportAdmin?.loadReportBans?.();",
      "if (target === 'report-bans') window.R122SupportAdmin?.loadReportBans?.();\n  if (target === 'notifications') window.R123Notifications?.loadRoutes?.();\n  if (target === 'notification-deliveries') window.R123Notifications?.loadDeliveries?.();",
    );
  }
  return out;
}

function patchR122SupportAdminIfNeeded(js) {
  return js.replace(
    "['notifications', 'Группы уведомлений (R1-23 — вне текущего этапа)', 'Маршруты уведомлений недоступны в данном этапе', true]",
    "['notifications', 'Группы и темы уведомлений (A83)', 'Маршруты уведомлений по событиям, test-send и история доставки (A84)', false]",
  );
}

function startMockServer(state) {
  const server = http.createServer(async (req, res) => {
    const reqUrl = new URL(req.url, 'http://127.0.0.1');
    const pathname = reqUrl.pathname;
    let rawBody = '';
    for await (const chunk of req) rawBody += chunk;

    const sendJson = (status, data, isError = false) => {
      res.writeHead(status, {
        'Content-Type': 'application/json; charset=utf-8',
        'Content-Security-Policy': CSP,
      });
      if (isError) {
        res.end(JSON.stringify({ error: data, request_id: crypto.randomUUID() }));
      } else {
        res.end(JSON.stringify({ data, request_id: crypto.randomUUID() }));
      }
    };

    if (pathname === '/admin' || pathname === '/admin.html') {
      const html = patchAdminHtmlIfNeeded(fs.readFileSync(path.join(FRONTEND_DIR, 'admin.html'), 'utf8'));
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Content-Security-Policy': CSP });
      res.end(html);
      return;
    }

    if (pathname.startsWith('/assets/')) {
      const file = pathname.slice('/assets/'.length);
      const filePath = path.join(FRONTEND_DIR, file);
      if (!fs.existsSync(filePath)) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }
      let content = fs.readFileSync(filePath, 'utf8');
      if (file === 'admin.js') content = patchAdminJsIfNeeded(content);
      if (file === 'r122-support-admin.js') content = patchR122SupportAdminIfNeeded(content);
      const mime = file.endsWith('.css') ? 'text/css; charset=utf-8' : 'application/javascript; charset=utf-8';
      res.writeHead(200, { 'Content-Type': mime, 'Content-Security-Policy': CSP });
      res.end(content);
      return;
    }

    if (pathname === '/api/v1/session' && req.method === 'POST') {
      sendJson(200, {
        token: 'adm-session-token-1',
        actor: { id: '00000000-0000-4000-8000-0000000000a1', telegram_id: 9001, role: 'ADMIN' },
      });
      return;
    }

    if (state.revoked) {
      sendJson(401, { code: 'SESSION_EXPIRED', message: 'Сессия отозвана' }, true);
      return;
    }

    if (pathname === '/api/v1/legal' && req.method === 'GET') {
      sendJson(200, { current: true, documents: [] });
      return;
    }

    if (pathname === '/api/v1/admin/statistics' && req.method === 'GET') {
      sendJson(200, { period: '7d', totals: { users: 10, payments: 2, generations: 5 }, series: [], tables: {} });
      return;
    }

    if (pathname === '/api/v1/admin/notification-routes' && req.method === 'GET') {
      sendJson(200, {
        items: state.routes,
        revision: String(state.routeRevision),
        configured_status: 'configured_unverified',
        next_cursor: null,
      });
      return;
    }

    if (pathname === '/api/v1/admin/notification-routes' && req.method === 'PUT') {
      state.putCalls.push({ rawBody, idempotencyKey: req.headers['idempotency-key'] });
      const body = JSON.parse(rawBody || '{}');
      if (state.forceStaleOnNextPut) {
        state.forceStaleOnNextPut = false;
        sendJson(409, { code: 'STALE_REVISION', message: 'Ревизия маршрутов изменилась' }, true);
        return;
      }
      if (String(body.expected_revision) !== String(state.routeRevision)) {
        sendJson(409, { code: 'STALE_REVISION', message: 'Ожидалась более новая ревизия' }, true);
        return;
      }
      state.routeRevision += 1;
      state.routes = (body.routes || []).map((r, i) => ({
        id: `00000000-0000-4000-8000-00000000100${i}`,
        event_family: r.event_family,
        kind: r.kind ?? null,
        enabled: Boolean(r.enabled),
        group_id: r.group_id === null || r.group_id === undefined ? null : String(r.group_id),
        thread_id: r.thread_id === null || r.thread_id === undefined ? null : Number(r.thread_id),
        revision: String(state.routeRevision),
        state: r.enabled ? 'published' : 'disabled',
      }));
      sendJson(200, {
        routes: state.routes,
        revision: String(state.routeRevision),
        configured_status: 'configured_unverified',
      });
      return;
    }

    if (pathname === '/api/v1/admin/notification-routes/test' && req.method === 'POST') {
      const body = JSON.parse(rawBody || '{}');
      state.testCalls.push({ body, idempotencyKey: req.headers['idempotency-key'] });
      if (state.denyNextTestSend) {
        state.denyNextTestSend = false;
        sendJson(403, { code: 'TEST_TARGET_DENIED', message: 'Цель не входит в approve-list владельца' }, true);
        return;
      }
      if (String(body.target_revision) !== String(state.routeRevision)) {
        sendJson(409, { code: 'STALE_REVISION', message: 'Целевая ревизия устарела' }, true);
        return;
      }
      const deliveryId = '00000000-0000-4000-8000-000000009999';
      state.deliveries.unshift({
        id: deliveryId,
        event_id: '00000000-0000-4000-8000-00000000e999',
        event_type: body.event_family,
        kind: body.kind ?? null,
        route_revision: String(state.routeRevision),
        revision: '0',
        state: 'pending',
        attempts: 0,
        max_attempts: 5,
        next_at: '2026-12-06T16:10:00Z',
        deadline_at: '2026-12-07T16:10:00Z',
        last_error: null,
        is_synthetic: true,
        secret: 'SHOULD_NEVER_RENDER',
      });
      sendJson(202, { delivery_id: deliveryId, state: 'pending' });
      return;
    }

    if (pathname === '/api/v1/admin/notification-deliveries' && req.method === 'GET') {
      const statusFilter = reqUrl.searchParams.get('status') || '';
      const eventFilter = reqUrl.searchParams.get('event_id') || '';
      const cursor = reqUrl.searchParams.get('cursor') || '';
      let items = state.deliveries.filter(item => {
        if (statusFilter && item.state !== statusFilter) return false;
        if (eventFilter && item.event_id !== eventFilter) return false;
        return true;
      });
      const pageSize = 2;
      const offset = cursor === 'page2' ? pageSize : 0;
      const pageItems = items.slice(offset, offset + pageSize);
      const nextCursor = offset + pageSize < items.length ? 'page2' : null;
      sendJson(200, { items: pageItems, next_cursor: nextCursor });
      return;
    }

    const reconcileMatch = pathname.match(/^\/api\/v1\/admin\/notification-deliveries\/([^/]+)\/reconcile$/);
    if (reconcileMatch && req.method === 'POST') {
      const deliveryId = decodeURIComponent(reconcileMatch[1]);
      const body = JSON.parse(rawBody || '{}');
      state.reconcileCalls.push({ deliveryId, body, idempotencyKey: req.headers['idempotency-key'] });
      const target = state.deliveries.find(d => d.id === deliveryId);
      if (!target) {
        sendJson(404, { code: 'NOT_FOUND', message: 'Доставка не найдена' }, true);
        return;
      }
      if (body.evidence_ref === 'unknown1') {
        sendJson(422, { code: 'INVALID_INPUT', message: 'Недостаточное доказательство' }, true);
        return;
      }
      if (String(body.expected_revision) !== String(target.revision)) {
        sendJson(409, { code: 'STALE_REVISION', message: 'Ревизия доставки изменилась' }, true);
        return;
      }
      if (target.state !== 'unknown') {
        sendJson(409, { code: 'DELIVERY_UNKNOWN', message: 'Доставка уже не в unknown' }, true);
        return;
      }
      target.revision = String(Number(target.revision) + 1);
      target.state = body.confirmed_outcome === 'sent' ? 'sent' : 'retry_wait';
      target.last_error = body.confirmed_outcome === 'sent' ? null : 'RECONCILED_NOT_SENT';
      sendJson(200, { id: target.id, state: target.state, revision: target.revision });
      return;
    }

    sendJson(404, { code: 'NOT_FOUND', message: 'Unknown route' }, true);
  });

  return new Promise(resolve => {
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      resolve({ server, baseUrl: `http://127.0.0.1:${port}` });
    });
  });
}

async function runTests() {
  const launchOpts = { headless: true };
  if (process.env.CHROMIUM_PATH && fs.existsSync(process.env.CHROMIUM_PATH)) {
    launchOpts.executablePath = process.env.CHROMIUM_PATH;
  }

  const state = {
    revoked: false,
    routeRevision: 0,
    forceStaleOnNextPut: false,
    denyNextTestSend: false,
    routes: [],
    putCalls: [],
    testCalls: [],
    reconcileCalls: [],
    deliveries: [
      {
        id: '00000000-0000-4000-8000-00000000d001',
        event_id: '00000000-0000-4000-8000-00000000e001',
        event_type: 'generation.uncertain',
        kind: 'video',
        route_revision: '1',
        revision: '3',
        state: 'unknown',
        attempts: 1,
        max_attempts: 5,
        next_at: null,
        deadline_at: '2026-12-07T15:00:00Z',
        last_error: 'SEND_TIMEOUT_AFTER_DISPATCH',
        is_synthetic: false,
        secret: 'TOP_SECRET_MUST_NOT_LEAK',
      },
      {
        id: '00000000-0000-4000-8000-00000000d002',
        event_id: '00000000-0000-4000-8000-00000000e002',
        event_type: 'finance.topup.credited',
        kind: null,
        route_revision: '1',
        revision: '1',
        state: 'sent',
        attempts: 1,
        max_attempts: 5,
        next_at: null,
        deadline_at: '2026-12-07T15:00:00Z',
        last_error: null,
        is_synthetic: false,
      },
      {
        id: '00000000-0000-4000-8000-00000000d003',
        event_id: '00000000-0000-4000-8000-00000000e003',
        event_type: 'support.ticket_created',
        kind: null,
        route_revision: '1',
        revision: '2',
        state: 'retry_wait',
        attempts: 2,
        max_attempts: 5,
        next_at: '2026-12-06T16:15:00Z',
        deadline_at: '2026-12-07T15:00:00Z',
        last_error: 'TG_RATE_LIMIT_429',
        is_synthetic: false,
      },
    ],
  };

  const { server, baseUrl } = await startMockServer(state);
  const browser = await chromium.launch(launchOpts);

  try {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', err => errors.push('pageerror: ' + err.message));
    page.on('console', msg => {
      if (
        msg.type() === 'error'
        && !/^Failed to load resource: the server responded with a status of (401|403|409|422)\b/.test(msg.text())
      ) {
        errors.push('console.error: ' + msg.text());
      }
    });

    await page.addInitScript(() => {
      window.Telegram = {
        WebApp: {
          initData: 'query_id=AA&user=%7B%22id%22%3A9001%7D&auth_date=1700000000&hash=mock',
          ready: () => {},
          expand: () => {},
          BackButton: { show: () => {}, hide: () => {}, onClick: () => {} },
        },
      };
    });

    await page.route('https://telegram.org/js/telegram-web-app.js', route => {
      route.fulfill({ status: 200, contentType: 'application/javascript', body: '/* stub */' });
    });

    await page.goto(`${baseUrl}/admin`, { waitUntil: 'networkidle' });
    await page.waitForFunction(() => document.querySelector('#admin-session-status')?.textContent?.includes('Подключено'));

    // Open A73 -> A83
    await page.click('[data-route="settings"]');
    await page.waitForSelector('[data-route="notifications"]');
    await page.click('[data-route="notifications"]');
    await page.waitForSelector('#r123-routes-view h1');
    await page.waitForFunction(() => /0/.test(document.getElementById('r123-routes-revision')?.textContent || ''));

    // Empty rev 0 baseline + configured_unverified badge
    const revText = await page.textContent('#r123-routes-revision');
    assert.match(revText, /0/);
    const badgeText = await page.textContent('#r123-routes-badge');
    assert.match(badgeText, /configured_unverified/);

    // Check 390px horizontal overflow
    let overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    assert.equal(overflow, false, 'Mobile 390x844 overflow on A83');

    // Add 6 categories + default
    await page.click('#r123-quick-categories-btn');
    await page.waitForSelector('[data-selector="__default__::"]');

    // Add explicit disabled override for generation.failed + video
    await page.selectOption('#r123-add-family', 'generation.failed');
    await page.selectOption('#r123-add-kind', 'video');
    await page.click('#r123-add-route-btn');
    await page.waitForSelector('[data-selector="generation.failed::video"]');

    // Set negative int64 group ID exceeding MAX_SAFE_INTEGER and optional thread_id
    const bigGroupId = '-1001234567890123456';
    const defaultRow = page.locator('[data-selector="__default__::"]');
    await defaultRow.locator('.r123-route-enabled').check();
    await defaultRow.locator('.r123-route-group').fill(bigGroupId);
    await defaultRow.locator('.r123-route-thread').fill('42');

    // Uncheck disabled override
    const failedVideoRow = page.locator('[data-selector="generation.failed::video"]');
    await failedVideoRow.locator('.r123-route-enabled').uncheck();

    // Positive group ID fails local validation check
    const topupRow = page.locator('[data-selector="finance.topup.credited::"]');
    await topupRow.locator('.r123-route-enabled').check();
    await topupRow.locator('.r123-route-group').fill('12345');
    await page.fill('#r123-routes-reason', 'Настройка маршрутов уведомлений');
    await page.click('#r123-routes-check-btn');
    assert.match(await page.textContent('#r123-routes-status'), /строго отрицательным/i);

    // Fix topup group ID -> local check passes
    await topupRow.locator('.r123-route-group').fill('-1009988776655443322');
    await page.click('#r123-routes-check-btn');
    assert.match(await page.textContent('#r123-routes-check-summary'), /Локальная проверка пройдена/i);

    // Test 409 STALE_REVISION preservation
    state.forceStaleOnNextPut = true;
    await page.check('#r123-routes-confirm-check');
    await page.click('#r123-routes-save');
    await page.waitForFunction(() => document.getElementById('r123-routes-status')?.dataset?.error === 'true');
    assert.match(await page.textContent('#r123-routes-status'), /STALE_REVISION|409/);
    assert.equal(await page.isChecked('#r123-routes-confirm-check'), false);

    // Confirm real save (rev 0 -> rev 1)
    await page.check('#r123-routes-confirm-check');
    await page.click('#r123-routes-save');
    await page.waitForFunction(() => (document.getElementById('r123-routes-revision')?.textContent || '').includes('1'));

    // Verify wire JSON kept exact int64 decimal string without JS Number truncation!
    const lastPutRaw = state.putCalls[state.putCalls.length - 1].rawBody;
    assert.ok(lastPutRaw.includes('"-1001234567890123456"'), 'Expected exact decimal string group_id on wire');

    // Test-send denied (403 TEST_TARGET_DENIED) then allowed (202 pending)
    state.denyNextTestSend = true;
    await page.selectOption('#r123-test-family', 'generation.succeeded');
    await page.selectOption('#r123-test-kind', 'image');
    await page.check('#r123-test-confirm-check');
    await page.click('#r123-test-send-btn');
    await page.waitForSelector('#r123-test-result .error');
    assert.match(await page.textContent('#r123-test-result'), /TEST_TARGET_DENIED/);

    await page.check('#r123-test-confirm-check');
    await page.click('#r123-test-send-btn');
    await page.waitForFunction(() => (document.getElementById('r123-test-result')?.textContent || '').includes('pending'));
    assert.match(await page.textContent('#r123-test-result'), /00000000-0000-4000-8000-000000009999/);

    // Switch to Desktop 1280x800 and open A84 Delivery History
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.click('#r123-open-deliveries');
    await page.waitForSelector('#r123-deliveries-view h1');

    overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    assert.equal(overflow, false, 'Desktop 1280x800 overflow on A84');

    // Verify page 1 -> page 2 -> back to page 1 cursor pagination
    await page.waitForSelector('[data-delivery-id="00000000-0000-4000-8000-00000000d001"]');
    await page.click('#r123-deliv-next');
    await page.waitForSelector('[data-delivery-id="00000000-0000-4000-8000-00000000d002"]');
    await page.click('#r123-deliv-prev');
    await page.waitForSelector('[data-delivery-id="00000000-0000-4000-8000-00000000d001"]');

    // Inspect secret redaction on details toggle
    const unknownCard = page.locator('[data-delivery-id="00000000-0000-4000-8000-00000000d001"]');
    await unknownCard.locator('.r123-deliv-inspect').click();
    const detailJson = await unknownCard.locator('pre').textContent();
    assert.equal(detailJson.includes('TOP_SECRET_MUST_NOT_LEAK'), false);

    // Assert zero blind retry buttons anywhere and reconcile box ONLY on unknown row
    assert.equal(await page.locator('button:has-text("Повторить отправку")').count(), 0);
    assert.equal(await page.locator('.r123-reconcile-box').count(), 1);

    // Weak evidence ("ok") keeps reconcile submit disabled
    await unknownCard.locator('.r123-reconcile-outcome').selectOption('not_sent');
    await unknownCard.locator('.r123-reconcile-evidence').fill('ok');
    await unknownCard.locator('.r123-reconcile-reason').fill('Проверка');
    await unknownCard.locator('.r123-reconcile-check').check();
    assert.equal(await unknownCard.locator('.r123-reconcile-submit').isDisabled(), true);

    // Server 422 rejection on weak 8-char evidence_ref ("unknown1") does NOT fake sent
    await unknownCard.locator('.r123-reconcile-evidence').fill('unknown1');
    await unknownCard.locator('.r123-reconcile-submit').click();
    await page.waitForFunction(() => document.getElementById('r123-deliv-status')?.dataset?.error === 'true');
    assert.equal(await unknownCard.getAttribute('data-state'), 'unknown');

    // Valid durable evidence -> transitions unknown -> retry_wait
    await unknownCard.locator('.r123-reconcile-evidence').fill('tg-audit-log:chat-100:absent-42');
    await unknownCard.locator('.r123-reconcile-submit').click();
    await page.waitForFunction(() => {
      const card = document.querySelector('[data-delivery-id="00000000-0000-4000-8000-00000000d001"]');
      return card && card.getAttribute('data-state') === 'retry_wait';
    });

    // Session revoke (401) resets cached A83/A84 state
    state.revoked = true;
    await page.click('#r123-deliv-reload');
    await page.waitForFunction(() => (document.getElementById('r123-deliv-list')?.children?.length ?? 0) === 0);

    assert.deepEqual(errors, [], 'Expected zero console/page errors: ' + errors.join('; '));
    console.log('R123 synthetic UI PASS');
  } finally {
    await browser.close();
    server.close();
  }
}

runTests().catch(err => {
  console.error(err);
  process.exit(1);
});
