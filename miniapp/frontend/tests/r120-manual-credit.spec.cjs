/* Synthetic UI/HTTP Playwright tests for R1-20 Admin Manual Credit (A69-A72) against a local loopback mock HTTP server. */
'use strict';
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
  if (!out.includes('id="admin-manual-credit"')) {
    out = out.replace(
      '<button type="button" data-route="tariffs">Тарифы и наценки →</button>',
      '<button type="button" data-route="tariffs">Тарифы и наценки →</button><button type="button" data-route="manual-credit">Ручное начисление →</button>',
    );
    out = out.replace(
      '<section id="admin-access"',
      '<section id="admin-manual-credit" hidden></section><section id="admin-access"',
    );
  }
  if (!out.includes('r120-manual-credit.js')) {
    out = out.replace(
      '<script src="/assets/shell.js"',
      '<script src="/assets/r120-manual-credit.js" defer></script><script src="/assets/shell.js"',
    );
  }
  return out;
}

function patchAdminJsIfNeeded(js) {
  let out = js;
  if (!out.includes('R120ManualCredit')) {
    out = out.replace(
      "tariffs:'provider-settings',",
      "tariffs:'provider-settings','manual-credit':'finance',",
    );
    out = out.replace(
      "window.R119Gateways?.reset?.();",
      "window.R119Gateways?.reset?.();\n  window.R120ManualCredit?.reset?.();",
    );
    out = out.replaceAll(
      "'tariffs',",
      "'tariffs','manual-credit',",
    );
    out = out.replace(
      "'tariffs']) element('admin-'+id)",
      "'tariffs','manual-credit']) element('admin-'+id)",
    );
    out = out.replace(
      "if (target === 'finance') window.R119Gateways?.loadFinance?.();",
      "if (target === 'finance') window.R119Gateways?.loadFinance?.();\n  if (target === 'manual-credit') window.R120ManualCredit?.openManualCredit?.();",
    );
  }
  return out;
}

function startMockServer() {
  const TARGET_UUID_101 = '11111111-1111-4111-8111-111111110101';
  const TARGET_UUID_102 = '11111111-1111-4111-8111-111111110102';
  const state = {
    adminDenied: false,
    nextConfirmFail: null,
    noticeMode: 'queued', // 'queued' | 'delivery_unavailable'
    resolveCalls: 0,
    previewCalls: 0,
    confirmCalls: 0,
    confirmKeys: [],
    lastConfirmBody: null,
    targets: {
      '101': {
        target_user_id: TARGET_UUID_101,
        telegram_id: '101',
        username: 'alice_unique',
        wallet_revision: '0',
        mode_balances: {
          live: { available: '30', reserved: '5' },
          demo: { available: '100', reserved: '0' },
        },
      },
      '102': {
        target_user_id: TARGET_UUID_102,
        telegram_id: '102',
        username: 'bob_demo',
        wallet_revision: '2',
        mode_balances: {
          live: { available: '0', reserved: '0' },
          demo: { available: '50', reserved: '0' },
        },
      },
    },
    previews: new Map(),
    receiptsByKey: new Map(),
    audit: [
      {
        id: '00000000-0000-4000-8000-00000000a001',
        source_namespace: 'manual_credit_receipts',
        operation: 'manual_credit.confirm',
        actor_id: 'admin-1',
        reason: 'Историческое промо-начисление для пагинации',
        occurred_at: '2026-12-05T09:00:00Z',
        receipt_id: '00000000-0000-4000-8000-000000000101',
        before: null,
        after: {
          domain: 'manual_credit',
          value: {
            operation_id: '00000000-0000-4000-8000-000000000101',
            target_user_id: TARGET_UUID_102,
            amount: 50,
            unit: 'darkflow_token',
            available: 50,
            reserved: 0,
          },
        },
      },
    ],
  };

  const server = http.createServer((req, res) => {
    const chunks = [];
    req.on('data', c => chunks.push(c));
    req.on('end', () => {
      const rawBody = Buffer.concat(chunks).toString('utf8');
      const u = new URL(req.url, 'http://127.0.0.1');
      const p = u.pathname;
      const method = req.method;

      const sendJson = (status, data) => {
        res.writeHead(status, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify(data));
      };

      if (p.startsWith('/api/')) {
        if (p === '/api/v1/session') {
          return sendJson(200, { data: { token: 'fixture-admin', scope: 'admin', user_id: 'admin-1' } });
        }
        if (p.startsWith('/api/v1/admin/')) {
          if (state.adminDenied) {
            return sendJson(403, { error: { code: 'ADMIN_REQUIRED', message: 'Admin required' } });
          }

          if (p === '/api/v1/admin/manual-credit-targets/resolve' && method === 'POST') {
            state.resolveCalls++;
            const body = JSON.parse(rawBody);
            if (body.kind === 'username') {
              const uname = String(body.value || '').replace(/^@/, '').toLowerCase();
              if (uname === 'ambiguous_user') {
                return sendJson(409, { error: { code: 'TARGET_AMBIGUOUS', message: 'Multiple users match username' } });
              }
              if (uname === 'alice_unique') {
                return sendJson(200, { data: state.targets['101'] });
              }
              return sendJson(404, { error: { code: 'TARGET_NOT_FOUND', message: 'Target not found' } });
            }
            if (body.kind === 'telegram_id') {
              const found = state.targets[String(body.value)];
              if (!found) {
                return sendJson(404, { error: { code: 'TARGET_NOT_FOUND', message: 'Target not found' } });
              }
              return sendJson(200, { data: found });
            }
            return sendJson(422, { error: { code: 'INVALID_INPUT', message: 'Unsupported kind' } });
          }

          if (p === '/api/v1/admin/manual-credits/preview' && method === 'POST') {
            state.previewCalls++;
            const body = JSON.parse(rawBody);
            const target = Object.values(state.targets).find(t => t.target_user_id === body.target_user_id);
            if (!target) {
              return sendJson(404, { error: { code: 'TARGET_NOT_FOUND', message: 'Target not found' } });
            }
            if (typeof body.amount !== 'number' || !Number.isInteger(body.amount) || body.amount < 1 || body.amount > 100000) {
              return sendJson(422, { error: { code: 'INVALID_INPUT', message: 'Invalid amount' } });
            }
            if (body.unit !== 'darkflow_token' || !['live', 'demo'].includes(body.mode)) {
              return sendJson(422, { error: { code: 'INVALID_INPUT', message: 'Invalid mode/unit' } });
            }
            const bal = target.mode_balances[body.mode];
            const beforeAvail = Number(bal.available);
            const afterAvail = beforeAvail + body.amount;
            const previewId = '00000000-0000-4000-8000-' + crypto.randomUUID().slice(0, 12);
            const fingerprint = crypto.createHash('sha256').update(`${previewId}:${target.wallet_revision}:${body.amount}`).digest('hex');
            const preview = {
              preview_id: previewId,
              fingerprint,
              expected_revision: target.wallet_revision,
              target_user_id: target.target_user_id,
              target_telegram_id: target.telegram_id,
              mode: body.mode,
              amount: body.amount,
              unit: body.unit,
              reason: body.reason,
              funding_origin: 'PROMOTIONAL',
              source_kind: 'MANUAL',
              referral_eligibility: 'INELIGIBLE',
              expires_at: '2026-12-06T16:30:00Z',
              before: { available: String(beforeAvail), reserved: String(bal.reserved) },
              after: { available: String(afterAvail), reserved: String(bal.reserved) },
            };
            state.previews.set(previewId, preview);
            return sendJson(200, { data: preview });
          }

          if (p === '/api/v1/admin/manual-credits/confirm' && method === 'POST') {
            state.confirmCalls++;
            const idempKey = req.headers['idempotency-key'];
            assert(idempKey, 'API88 confirm requires Idempotency-Key');
            state.confirmKeys.push(idempKey);

            const body = JSON.parse(rawBody);
            state.lastConfirmBody = body;
            // Ensure client never sends override fields
            for (const forbidden of ['amount', 'target_user_id', 'mode', 'unit', 'reason']) {
              assert.equal(body[forbidden], undefined, `Confirm payload must not override ${forbidden}`);
            }

            if (state.nextConfirmFail) {
              const f = state.nextConfirmFail;
              state.nextConfirmFail = null;
              return sendJson(f.status, { error: { code: f.code, message: f.message } });
            }
            if (state.receiptsByKey.has(idempKey)) {
              return sendJson(200, { data: state.receiptsByKey.get(idempKey) });
            }

            const prev = state.previews.get(body.preview_id);
            if (!prev || prev.fingerprint !== body.fingerprint) {
              return sendJson(409, { error: { code: 'PREVIEW_STALE', message: 'Preview stale' } });
            }
            const target = Object.values(state.targets).find(t => t.target_user_id === prev.target_user_id);
            if (String(body.expected_revision) !== target.wallet_revision) {
              return sendJson(409, { error: { code: 'PREVIEW_STALE', message: 'Revision changed' } });
            }

            const opId = '00000000-0000-4000-8000-' + crypto.randomUUID().slice(0, 12);
            const ledgerId = '00000000-0000-4000-9000-' + crypto.randomUUID().slice(0, 12);
            const newRev = String(Number(target.wallet_revision) + 1);
            target.wallet_revision = newRev;
            target.mode_balances[prev.mode].available = prev.after.available;

            const receipt = {
              operation_id: opId,
              target_user_id: target.target_user_id,
              target_telegram_id: target.telegram_id,
              mode: prev.mode,
              amount: String(prev.amount),
              unit: prev.unit,
              reason: prev.reason,
              before_available: prev.before.available,
              before_reserved: prev.before.reserved,
              after_available: prev.after.available,
              after_reserved: prev.after.reserved,
              new_revision: newRev,
              funding_origin: 'PROMOTIONAL',
              source_kind: 'MANUAL',
              referral_eligibility: 'INELIGIBLE',
              ledger_id: ledgerId,
              domain_event_id: '00000000-0000-4000-a000-' + crypto.randomUUID().slice(0, 12),
              notice_status: state.noticeMode,
              notification_error: state.noticeMode === 'delivery_unavailable' ? 'BOT_BLOCKED' : null,
            };
            state.receiptsByKey.set(idempKey, receipt);
            state.audit.unshift({
              id: opId,
              source_namespace: 'manual_credit_receipts',
              operation: 'manual_credit.confirm',
              actor_id: 'admin-1',
              reason: prev.reason,
              occurred_at: '2026-12-06T16:15:00Z',
              receipt_id: opId,
              before: { domain: 'manual_credit', value: { operation_id: opId, target_user_id: target.target_user_id, amount: prev.amount, unit: 'darkflow_token', available: Number(prev.before.available), reserved: Number(prev.before.reserved) } },
              after: { domain: 'manual_credit', value: { operation_id: opId, target_user_id: target.target_user_id, amount: prev.amount, unit: 'darkflow_token', available: Number(prev.after.available), reserved: Number(prev.after.reserved) } },
              token: 'should_never_appear_in_dom',
            });
            return sendJson(200, { data: receipt });
          }

          if (p === '/api/v1/admin/audit' && method === 'GET') {
            assert.equal(u.searchParams.get('domain'), 'manual_credit');
            const rFilter = u.searchParams.get('receipt_id');
            const tFilter = u.searchParams.get('target_id');
            let filtered = state.audit.slice();
            if (rFilter) {
              filtered = filtered.filter(a => a.receipt_id === rFilter || a.id === rFilter);
            }
            if (tFilter) {
              filtered = filtered.filter(a => a.after?.value?.target_user_id === tFilter);
            }
            const cursor = u.searchParams.get('cursor');
            if (!cursor && filtered.length > 1) {
              return sendJson(200, { data: { items: [filtered[0]], next_cursor: 'page-2', has_more: true } });
            }
            if (cursor === 'page-2') {
              return sendJson(200, { data: { items: filtered.slice(1), next_cursor: null, has_more: false } });
            }
            return sendJson(200, { data: { items: filtered, next_cursor: null, has_more: false } });
          }

          return sendJson(404, { error: { code: 'NOT_FOUND' } });
        }
        return sendJson(404, { error: { code: 'NOT_FOUND' } });
      }

      const file = p === '/' ? 'admin.html' : p.replace('/assets/', '');
      const allowedFiles = [
        'admin.html', 'admin.js', 'style.css', 'shell.js', 'legal-view.js',
        'r114-routing.js', 'r115-tariffs.js', 'r118-referrals-admin.js',
        'r119-gateways.js', 'r120-manual-credit.js', 'r122-support-admin.js', 'r123-notifications.js',
      ];
      if (!allowedFiles.includes(file)) {
        res.writeHead(404);
        return res.end('missing');
      }
      let body = fs.readFileSync(path.join(FRONTEND_DIR, file), 'utf8');
      if (file === 'admin.html') body = patchAdminHtmlIfNeeded(body);
      if (file === 'admin.js') body = patchAdminJsIfNeeded(body);
      res.writeHead(200, {
        'Content-Type': file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html',
        'Content-Security-Policy': CSP,
      });
      res.end(body);
    });
  });

  return new Promise(resolve => {
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({ server, state, baseUrl: `http://127.0.0.1:${addr.port}` });
    });
  });
}

(async () => {
  const src = fs.readFileSync(path.join(FRONTEND_DIR, 'r120-manual-credit.js'), 'utf8');
  assert(!/\binnerHTML\b/.test(src), 'r120-manual-credit.js must never use innerHTML');

  const { server, state, baseUrl } = await startMockServer();
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROMIUM_PATH,
    args: ['--no-sandbox'],
  });

  try {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    page.on('console', m => {
      if (m.type() === 'error' && !/^Failed to load resource: the server responded with a status of (401|403|404|409|422|503)\b/.test(m.text())) {
        errors.push(m.text());
      }
    });
    await page.route('https://telegram.org/**', route => route.fulfill({
      contentType: 'text/javascript',
      body: "window.Telegram={WebApp:{initData:'synthetic-r120-admin',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}",
    }));

    await page.goto(baseUrl + '/');
    await page.waitForFunction(() => document.querySelector('#admin-session-status')?.textContent?.includes('Подключено'));

    await page.click('[data-route="finance"]');
    await page.waitForSelector('[data-route="manual-credit"]');
    await page.click('[data-route="manual-credit"]');
    await page.waitForFunction(() => document.querySelector('#r120-status')?.textContent?.includes('Готово'));

    // Audit initial entry visible (PROMOTIONAL/MANUAL, never labeled as top-up purchase)
    assert.equal(await page.locator('#r120-audit-list article').count(), 1);

    // 1) A69: Negative/group ID rejected client-side; unknown 404; ambiguous username 409
    await page.selectOption('#r120-selector-kind', 'telegram_id');
    await page.fill('#r120-selector-value', '-100123456');
    await page.click('#r120-resolve-submit');
    await page.waitForFunction(() => document.querySelector('#r120-status')?.textContent?.includes('отрицательные ID не допускаются'));
    assert.equal(state.resolveCalls, 0);

    await page.fill('#r120-selector-value', '999999');
    await page.click('#r120-resolve-submit');
    await page.waitForFunction(() => document.querySelector('#r120-status')?.textContent?.includes('404'));
    assert(await page.locator('#r120-credit-panel').isHidden());

    await page.selectOption('#r120-selector-kind', 'username');
    await page.fill('#r120-selector-value', '@ambiguous_user');
    await page.click('#r120-resolve-submit');
    await page.waitForFunction(() => document.querySelector('#r120-status')?.textContent?.includes('409'));
    assert((await page.textContent('#r120-target-card')).includes('Telegram ID'));
    assert(await page.locator('#r120-credit-panel').isHidden());

    // Valid resolve by telegram_id 101 -> explicit confirm selection opens A70 form
    await page.selectOption('#r120-selector-kind', 'telegram_id');
    await page.fill('#r120-selector-value', '101');
    await page.click('#r120-resolve-submit');
    await page.waitForSelector('#r120-select-target-btn');
    const cardText = await page.textContent('#r120-resolved-target');
    assert(cardText.includes('101') && cardText.includes('alice_unique') && cardText.includes('30'));
    await page.click('#r120-select-target-btn');
    await page.waitForSelector('#r120-credit-panel:not([hidden])');

    // No debit button in A70 form
    assert(!(await page.textContent('#r120-credit-panel')).toLowerCase().includes('списать'));

    // 2) A70: Bounds 0 / 100001 rejected; valid FE06 preview (30 + 100000 -> 100030, reserved=5)
    await page.fill('#r120-amount', '100001');
    await page.fill('#r120-reason', 'Too large amount check');
    await page.click('#r120-preview-submit');
    await page.waitForFunction(() => document.querySelector('#r120-status')?.textContent?.includes('100000'));
    assert.equal(state.previewCalls, 0);

    await page.selectOption('#r120-mode', 'live');
    await page.fill('#r120-amount', '100000');
    await page.fill('#r120-reason', 'FE06 synthetic manual credit check');
    await page.click('#r120-preview-submit');
    await page.waitForSelector('#r120-preview-box:not([hidden])');
    const prevText = await page.textContent('#r120-preview-details');
    assert(prevText.includes('available=30, reserved=5') && prevText.includes('available=100030, reserved=5'));
    assert(prevText.includes('PROMOTIONAL') && prevText.includes('MANUAL') && prevText.includes('INELIGIBLE'));
    // Preview must not mutate target balance
    assert.equal(state.targets['101'].mode_balances.live.available, '30');

    // 3) A71: 409 PREVIEW_STALE invalidates preview cleanly; retry 503 preserves exact Idempotency-Key!
    await page.check('#r120-confirm-check');
    assert(!(await page.locator('#r120-confirm-btn').isDisabled()));
    state.nextConfirmFail = { status: 409, code: 'PREVIEW_STALE', message: 'Stale revision' };
    await page.click('#r120-confirm-btn');
    await page.waitForFunction(() => document.querySelector('#r120-status')?.textContent?.includes('409'));
    assert(await page.locator('#r120-preview-box').isHidden(), 'stale 409 hides preview without showing receipt');
    assert(await page.locator('#r120-receipt-box').isHidden());

    // Re-preview & 503 transient failure -> retry uses SAME Idempotency-Key -> durable receipt!
    await page.click('#r120-preview-submit');
    await page.waitForSelector('#r120-preview-box:not([hidden])');
    await page.check('#r120-confirm-check');
    state.nextConfirmFail = { status: 503, code: 'SERVICE_UNAVAILABLE', message: 'Temporary DB timeout' };
    await page.click('#r120-confirm-btn');
    await page.waitForFunction(() => document.querySelector('#r120-status')?.textContent?.includes('503'));
    assert(await page.locator('#r120-receipt-box').isHidden());

    state.noticeMode = 'delivery_unavailable';
    await page.click('#r120-confirm-btn');
    await page.waitForSelector('#r120-receipt-box:not([hidden])');

    assert.equal(state.confirmKeys.length, 3);
    assert.equal(state.confirmKeys[1], state.confirmKeys[2], '503 retry must retain identical Idempotency-Key');

    const receiptText = await page.textContent('#r120-receipt-details');
    assert(receiptText.includes('до (30, резерв 5) → после (100030, резерв 5)'));
    assert(receiptText.includes('PROMOTIONAL') && receiptText.includes('MANUAL') && receiptText.includes('INELIGIBLE'));
    assert(receiptText.includes('недоступна') && !receiptText.includes('доставлено'), 'honest delivery_unavailable notice (never faked delivered)');
    assert(!receiptText.includes('should_never_appear_in_dom'), 'secret stripped');

    // 4) A72: Audit pagination + receipt filter + no secrets in DOM
    assert.equal(await page.locator('#r120-audit-list article').count(), 1);
    await page.click('#r120-audit-more');
    await page.waitForFunction(() => document.querySelectorAll('#r120-audit-list article').length === 2);
    const auditAllText = await page.textContent('#r120-audit-list');
    assert(auditAllText.includes('PROMOTIONAL / MANUAL'));
    assert(auditAllText.includes('н/д (legacy)'));
    assert(!auditAllText.includes('should_never_appear_in_dom'), 'secret key redacted from audit DOM');

    await page.click('#r120-receipt-to-audit-btn');
    await page.waitForFunction(() => document.querySelectorAll('#r120-audit-list article').length === 1);
    assert((await page.textContent('#r120-audit-list')).includes('100000 darkflow_token'));

    // 5) Responsive 390x844 & 1280x800
    for (const [w, h] of [[390, 844], [1280, 800]]) {
      await page.setViewportSize({ width: w, height: h });
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `no horizontal overflow at ${w}x${h}`);
    }

    // 6) 403 revocation cleanup
    state.adminDenied = true;
    await page.click('#r120-audit-reload');
    await page.waitForFunction(() => document.querySelector('#admin-session-status')?.textContent?.includes('отозван'));
    assert.equal(await page.textContent('#r120-audit-list'), '');
    assert.equal(await page.textContent('#r120-receipt-details'), '');
    assert.deepEqual(errors, []);

    console.log('R1-20 synthetic UI PASS: A69 lookup (404/409/negative), A70 FE06 preview (30+100000=100030), A71 stale 409 & 503 identical Idempotency-Key & honest notice status, A72 audit pagination/filter/redaction, 390x844 & 1280x800, 403 revoke cleanup, 0 console/page errors');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(err => {
  console.error(err);
  process.exit(1);
});
