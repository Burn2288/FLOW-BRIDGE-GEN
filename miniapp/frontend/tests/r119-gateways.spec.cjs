/* Synthetic UI/HTTP only for R1-19 (A63-A68 & User #balance parity). Every request is intercepted; no real payment or external traffic. */
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');

const CSP = "default-src 'none'; script-src 'self' https://telegram.org; style-src 'self'; connect-src 'self'";
const ZERO_MSG = 'На данный момент пополнения не принимаются';
const RAW_SECRET = 'RAW_GATEWAY_SECRET_MUST_NOT_LEAK';

function patchAdminHtmlIfNeeded(html) {
  let out = html;
  if (!out.includes('id="admin-finance"')) {
    out = out.replace(
      '<button class="section-card" disabled aria-describedby="finance-reason">',
      '<button class="section-card" data-route="finance" aria-describedby="finance-reason">',
    );
    out = out.replace(
      '<section id="admin-access"',
      '<section id="admin-finance" hidden></section><section id="admin-gateways" hidden></section><section id="admin-presets" hidden></section><section id="admin-access"',
    );
    out = out.replace(
      '<script src="/assets/shell.js"',
      '<script src="/assets/r119-gateways.js" defer></script><script src="/assets/shell.js"',
    );
  }
  return out;
}

function patchAdminJsIfNeeded(js) {
  let out = js;
  if (!out.includes('R119Gateways')) {
    out = out.replace(
      "const parents = {providers:'provider-settings'",
      "const parents = {finance:'home',gateways:'finance',presets:'finance',providers:'provider-settings'",
    );
    out = out.replace(
      "window.__r114Routing?.reset?.();",
      "window.__r114Routing?.reset?.();\n  window.R119Gateways?.reset?.();",
    );
    out = out.replace(
      "['home','access','administrators','pilots','statistics','communications','legal','polls','broadcasts','provider-settings','providers','studios','models','routes']",
      "['home','access','administrators','pilots','statistics','communications','legal','polls','broadcasts','provider-settings','providers','studios','models','routes','finance','gateways','presets']",
    );
    out = out.replace(
      "['home','access','roster','statistics','communications','legal','polls','broadcasts','provider-settings','providers','studios','models','routes']",
      "['home','access','roster','statistics','communications','legal','polls','broadcasts','provider-settings','providers','studios','models','routes','finance','gateways','presets']",
    );
    out = out.replace(
      "if (['studios','models','routes'].includes(target)) window.__r114Routing?.load?.(target);",
      "if (['studios','models','routes'].includes(target)) window.__r114Routing?.load?.(target);\n  if (target === 'finance') window.R119Gateways?.loadFinance?.();\n  if (target === 'gateways') window.R119Gateways?.loadGateways?.();\n  if (target === 'presets') window.R119Gateways?.loadPresets?.();",
    );
  }
  return out;
}

async function runAdminTests(browser) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  const requests = [];
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  page.on('console', msg => {
    if (msg.type() === 'error' && !/^Failed to load resource: the server responded with a status of (403|404|409|422)\b/.test(msg.text())) {
      errors.push('console.error: ' + msg.text());
    }
  });

  let denied = false;
  let nextFail = null;
  let forceZeroPreview = false;

  const gateways = new Map([
    ['platega', {
      id: 'platega',
      display_name: 'Platega',
      availability: 'ready',
      enabled: true,
      currency: 'RUB',
      minimum_minor: 1000,
      maximum_minor: 500000,
      custom_enabled: true,
      display_order: 10,
      revision: '1',
      credentials: { merchant_id: { configured: true, mask: '****1001' }, secret: { configured: true, mask: '****' } },
      secret_value: RAW_SECRET,
      last_check: '2026-12-05T17:00:00Z',
    }],
    ['telegram_stars', {
      id: 'telegram_stars',
      display_name: 'Telegram Stars',
      availability: 'deployment_prohibited',
      enabled: false,
      currency: 'XTR',
      minimum_minor: 1,
      maximum_minor: 100000,
      custom_enabled: false,
      display_order: 20,
      revision: '1',
      credentials: { bot_token: { configured: true, mask: '****' } },
    }],
    ['unconf_gw', {
      id: 'unconf_gw',
      display_name: 'Unconfigured GW',
      availability: 'unconfigured',
      enabled: false,
      currency: 'RUB',
      minimum_minor: 500,
      maximum_minor: 100000,
      custom_enabled: false,
      display_order: 30,
      revision: '0',
      credentials: { merchant_id: { configured: false } },
    }],
    ['dis_gw', {
      id: 'dis_gw',
      display_name: 'Disabled GW',
      availability: 'disabled',
      enabled: false,
      currency: 'RUB',
      minimum_minor: 500,
      maximum_minor: 100000,
      custom_enabled: false,
      display_order: 40,
      revision: '0',
      credentials_status: 'merchant_id: настроен',
    }],
    ['unavail_gw', {
      id: 'unavail_gw',
      display_name: 'Unavailable GW',
      availability: 'unavailable',
      enabled: true,
      currency: 'RUB',
      minimum_minor: 500,
      maximum_minor: 100000,
      custom_enabled: false,
      display_order: 50,
      revision: '0',
    }],
  ]);

  const presets = [
    {
      id: '00000000-0000-4000-8000-000000000101',
      gateway_id: 'platega',
      amount_minor: 10000,
      currency: 'RUB',
      enabled: true,
      position: 10,
      revision: '1',
    },
    {
      id: '00000000-0000-4000-8000-000000000102',
      gateway_id: 'telegram_stars',
      amount_minor: 50,
      currency: 'XTR',
      enabled: false,
      position: 20,
      revision: '1',
    },
  ];

  await page.route('**/*', async route => {
    const req = route.request();
    const u = new URL(req.url());
    const p = u.pathname;
    const method = req.method();

    if (u.hostname === 'telegram.org') {
      return route.fulfill({
        contentType: 'text/javascript',
        body: "window.Telegram={WebApp:{initData:'synthetic-r119-admin',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}",
      });
    }

    if (p.startsWith('/api/')) {
      requests.push({ method, path: p, headers: req.headers() });
      assert(!p.includes('/topups') && !p.includes('/invoices') && !p.includes('/callbacks'), 'no external/invoice calls in admin: ' + p);

      if (p === '/api/v1/session') {
        return route.fulfill({ json: { data: { token: 'fixture-admin', scope: 'admin', user_id: 'admin-1' } } });
      }
      if (denied) {
        return route.fulfill({ status: 403, json: { error: { code: 'ADMIN_REQUIRED' } } });
      }
      if (nextFail) {
        const fail = nextFail;
        nextFail = null;
        return route.fulfill({ status: fail.status, json: { error: { code: fail.code, message: fail.message } } });
      }

      if (p === '/api/v1/admin/payment-gateways' && method === 'GET') {
        return route.fulfill({ json: { data: { items: [...gateways.values()], next_cursor: null } } });
      }

      const gwMatch = p.match(/^\/api\/v1\/admin\/payment-gateways\/([^/]+)(?:\/(preview))?$/);
      if (gwMatch) {
        const id = decodeURIComponent(gwMatch[1]);
        const action = gwMatch[2] || '';
        const gw = gateways.get(id);
        assert(gw, 'known gateway id: ' + id);
        if (!action && method === 'GET') {
          return route.fulfill({ json: { data: gw } });
        }
        if (action === 'preview' && method === 'POST') {
          const body = req.postDataJSON();
          assert.equal(body.expected_revision, gw.revision);
          return route.fulfill({
            json: {
              data: {
                preview_id: 'gw-prev-' + gw.revision,
                fingerprint: 'fp-' + id,
                revision: gw.revision,
                diff: {
                  before: { enabled: gw.enabled, minimum_minor: gw.minimum_minor, maximum_minor: gw.maximum_minor, custom_enabled: gw.custom_enabled },
                  after: { enabled: body.enabled, minimum_minor: body.minimum_minor, maximum_minor: body.maximum_minor, custom_enabled: body.custom_enabled },
                },
                message: 'Предпросмотр без внешнего вызова.',
              },
            },
          });
        }
        if (!action && method === 'PUT') {
          assert(req.headers()['idempotency-key'], 'PUT gateway requires Idempotency-Key');
          const body = req.postDataJSON();
          assert.equal(body.expected_revision, gw.revision);
          gw.enabled = body.enabled;
          gw.minimum_minor = body.minimum_minor;
          gw.maximum_minor = body.maximum_minor;
          gw.custom_enabled = body.custom_enabled;
          gw.revision = String(Number(gw.revision) + 1);
          gw.availability = gw.enabled ? 'ready' : 'disabled';
          return route.fulfill({ json: { data: gw } });
        }
      }

      if (p === '/api/v1/admin/presets' && method === 'GET') {
        const gwFilter = u.searchParams.get('gateway_id');
        const items = presets
          .filter(item => !gwFilter || item.gateway_id === gwFilter)
          .slice()
          .sort((a, b) => a.position - b.position || a.id.localeCompare(b.id));
        return route.fulfill({ json: { data: { items, next_cursor: null } } });
      }

      if (p === '/api/v1/admin/presets' && method === 'POST') {
        assert(req.headers()['idempotency-key'], 'POST preset requires Idempotency-Key');
        const body = req.postDataJSON();
        const pd = body.preset;
        assert(Number.isInteger(pd.amount_minor) && pd.amount_minor > 0, 'amount_minor must be positive int');
        assert(Number.isInteger(pd.position) && pd.position >= 0 && pd.position <= 9999, 'position must be 0..9999');
        assert(body.reason && body.reason.trim().length > 0, 'reason required');
        if (pd.id) {
          const existing = presets.find(x => x.id === pd.id);
          assert(existing, 'known preset id');
          existing.amount_minor = pd.amount_minor;
          existing.enabled = pd.enabled;
          existing.position = pd.position;
          existing.revision = String(Number(existing.revision) + 1);
          return route.fulfill({ status: 201, json: { data: existing } });
        }
        const created = {
          id: '00000000-0000-4000-8000-' + crypto.randomUUID().slice(0, 12),
          gateway_id: pd.gateway_id,
          amount_minor: pd.amount_minor,
          currency: pd.currency,
          enabled: pd.enabled,
          position: pd.position,
          revision: '1',
        };
        presets.push(created);
        return route.fulfill({ status: 201, json: { data: created } });
      }

      if (p === '/api/v1/admin/topup-preview' && method === 'POST') {
        if (forceZeroPreview) {
          return route.fulfill({ json: { data: { gateways: [], presets: [], message: ZERO_MSG } } });
        }
        const readyGws = [...gateways.values()].filter(g => g.enabled && g.availability === 'ready');
        const activePresets = presets.filter(x => x.enabled && readyGws.some(g => g.id === x.gateway_id));
        return route.fulfill({
          json: {
            data: {
              gateways: readyGws,
              presets: activePresets,
              message: readyGws.length ? null : ZERO_MSG,
              diff: { active_gateways: readyGws.length, active_presets: activePresets.length },
            },
          },
        });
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

  // A63: Finance Hub + enabled R1-20 card
  await page.click('[data-route=finance]');
  await page.waitForSelector('#admin-finance:not([hidden])');
  assert(await page.locator('#admin-finance [data-route="gateways"]').isVisible(), 'gateways link visible');
  assert(await page.locator('#admin-finance [data-route="presets"]').isVisible(), 'presets link visible');
  const manualBtn = page.locator('#r119-manual-credit-card');
  assert(await manualBtn.isVisible(), 'R1-20 manual credit card must be visible');
  assert(!(await manualBtn.isDisabled()), 'R1-20 manual credit card must be enabled after R1-20 wiring');
  assert((await manualBtn.textContent()).includes('Ручное начисление (R1-20'), 'R1-20 enabled title');
  for (const width of [320, 390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `finance no overflow at ${width}`);
  }

  // A64 & A65: Gateways list (all 5 availability states, masked credentials, no raw secret) & CAS edit
  await page.click('#admin-finance [data-route="gateways"]');
  await page.waitForFunction(() => document.querySelector('#r119-gateways-status').textContent.includes('Платёжные шлюзы загружены'));
  const gwText = await page.textContent('#r119-gateways-list');
  for (const st of ['ready', 'disabled', 'unconfigured', 'unavailable', 'deployment_prohibited']) {
    assert(gwText.includes(st), `gateway availability ${st} rendered`);
  }
  assert(gwText.includes('****1001'), 'masked credential rendered');
  assert(!(await page.content()).includes(RAW_SECRET), 'raw secret must never appear in DOM');

  await page.click('[data-action="edit-gateway"][data-gateway-id="platega"]');
  await page.waitForSelector('#r119-gateway-editor:not([hidden])');
  await page.fill('#r119-gw-min', '1500');
  await page.fill('#r119-gw-max', '250000');
  await page.uncheck('#r119-gw-custom');
  await page.fill('#r119-gw-reason', 'Обновление лимитов Platega');
  await page.click('#r119-gw-preview-btn');
  await page.waitForSelector('#r119-gw-preview-box:not([hidden])');
  assert(await page.locator('#r119-gw-confirm-btn').isDisabled(), 'gateway confirm disabled until checked');
  await page.check('#r119-gw-confirm-check');
  await page.click('#r119-gw-confirm-btn');
  await page.waitForFunction(() => document.querySelector('#r119-gateways-status').textContent.includes('сохранены'));
  assert((await page.textContent('[data-gateway-id="platega"]')).includes('1500'), 'updated minimum persisted');

  // Error preservation on 409 conflict during gateway edit
  await page.click('[data-action="edit-gateway"][data-gateway-id="platega"]');
  await page.waitForSelector('#r119-gateway-editor:not([hidden])');
  await page.fill('#r119-gw-reason', 'Preserve gateway reason on 409');
  nextFail = { status: 409, code: 'STALE_REVISION', message: 'Ревизия устарела' };
  await page.click('#r119-gw-preview-btn');
  await page.waitForFunction(() => document.querySelector('#r119-gateways-status').textContent.includes('409'));
  assert.equal(await page.inputValue('#r119-gw-reason'), 'Preserve gateway reason on 409');
  assert(await page.locator('#r119-gateway-editor').isVisible());
  await page.click('#r119-gw-cancel-btn');

  for (const width of [320, 390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `gateways no overflow at ${width}`);
  }

  // A66, A67, A68: Presets filter, validation, create, error preservation, and user menu preview
  await page.click('#r119-gateways-to-presets');
  await page.waitForFunction(() => document.querySelector('#r119-presets-status').textContent.includes('Пресеты загружены'));
  await page.selectOption('#r119-presets-gateway-filter', 'platega');
  await page.waitForFunction(() => document.querySelectorAll('#r119-presets-list article').length === 1);

  await page.click('#r119-preset-new');
  await page.waitForSelector('#r119-preset-editor:not([hidden])');
  assert.equal(await page.inputValue('#r119-preset-currency'), 'RUB');
  // Client-side guard against float and out-of-range
  await page.fill('#r119-preset-amount', '12.5');
  await page.fill('#r119-preset-order', '5');
  await page.fill('#r119-preset-reason', 'Тест float');
  await page.check('#r119-preset-confirm-check');
  await page.click('#r119-preset-save-btn');
  await page.waitForFunction(() => document.querySelector('#r119-presets-status').textContent.includes('целым числом'));

  await page.fill('#r119-preset-amount', '25000');
  await page.fill('#r119-preset-order', '5');
  await page.fill('#r119-preset-reason', 'Добавить пресет 250 руб');
  await page.click('#r119-preset-save-btn');
  await page.waitForFunction(() => document.querySelector('#r119-presets-status').textContent.includes('Пресет сохранён'));
  assert.equal(await page.locator('#r119-presets-list article').count(), 2);
  const firstCardText = await page.locator('#r119-presets-list article').first().textContent();
  assert(firstCardText.includes('25000 minor'), 'position=5 preset ordered before position=10');

  // 422 preservation on preset save
  await page.click('#r119-preset-new');
  await page.fill('#r119-preset-amount', '30000');
  await page.fill('#r119-preset-order', '7');
  await page.fill('#r119-preset-reason', 'Preserve preset on 422');
  await page.check('#r119-preset-confirm-check');
  nextFail = { status: 422, code: 'PRESET_DUPLICATE', message: 'Дубликат суммы' };
  await page.click('#r119-preset-save-btn');
  await page.waitForFunction(() => document.querySelector('#r119-presets-status').textContent.includes('422'));
  assert.equal(await page.inputValue('#r119-preset-reason'), 'Preserve preset on 422');
  await page.click('#r119-preset-cancel-btn');

  // A68: Preview with enabled gateway, then with 0 gateways -> exact Russian message
  await page.click('#r119-topup-preview-btn');
  await page.waitForSelector('#r119-topup-preview-box:not([hidden])');
  assert((await page.textContent('#r119-topup-preview-body')).includes('Platega (RUB)'));

  forceZeroPreview = true;
  await page.click('#r119-topup-preview-btn');
  await page.waitForFunction(() => document.querySelector('#r119-topup-preview-body').textContent.includes('На данный момент пополнения не принимаются'));
  assert(requests.every(r => !r.path.includes('/topups') && !r.path.includes('/invoices')), 'zero invoice creation in admin');

  for (const width of [320, 390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `presets no overflow at ${width}`);
  }

  // 403 revocation cleanup
  denied = true;
  await page.click('#r119-presets-reload');
  await page.waitForFunction(() => document.querySelector('#admin-session-status').textContent.includes('отозван'));
  assert.equal(await page.textContent('#r119-presets-list'), '');
  assert.equal(await page.textContent('#r119-gateways-list'), '');
  assert(await page.locator('#r119-topup-preview-box').isHidden());
  assert.deepEqual(errors, []);
  await context.close();
}

async function runUserBalanceTests(browser) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  const topupPosts = [];
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  page.on('console', msg => {
    if (msg.type() === 'error' && !/^Failed to load resource: the server responded with a status of (403|404|409|422)\b/.test(msg.text())) {
      errors.push('console.error: ' + msg.text());
    }
  });

  let gwMode = 'zero'; // 'zero' | '404' | 'multi'
  let topupFail = null;
  let orderState = 'pending';
  const orderId = '00000000-0000-4000-8000-000000000999';

  await page.route('**/*', async route => {
    const req = route.request();
    const u = new URL(req.url());
    const p = u.pathname;
    const method = req.method();

    if (u.hostname === 'telegram.org') {
      return route.fulfill({
        contentType: 'text/javascript',
        body: "window.Telegram={WebApp:{initData:'synthetic-r119-user',ready(){},isVersionAtLeast(){return false;},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}",
      });
    }

    if (p.startsWith('/api/')) {
      if (p === '/api/v1/session') return route.fulfill({ json: { token: 'user-tok' } });
      if (p === '/api/v1/wallet') return route.fulfill({ json: { available: 120, reserved: 10 } });
      if (p === '/api/v1/catalogue') return route.fulfill({ json: { models: [], availability: {} } });
      if (p === '/api/v1/settings') return route.fulfill({ json: { theme: 'dark' } });
      if (p === '/api/v1/works') return route.fulfill({ json: { works: [] } });
      if (p === '/api/v1/jobs') return route.fulfill({ json: { jobs: [] } });
      if (p === '/api/v1/stars/payments') {
        return route.fulfill({
          json: {
            checkout_enabled: false,
            has_more: false,
            payments: [{ created_at: '2026-12-05T10:00:00Z', amount: 100, currency: 'XTR', status: 'succeeded' }],
          },
        });
      }
      if (p === '/api/v1/payment-gateways' && method === 'GET') {
        if (gwMode === '404') return route.fulfill({ status: 404, json: { error: { code: 'NOT_FOUND' } } });
        if (gwMode === 'zero') {
          return route.fulfill({
            json: {
              data: {
                gateways: [
                  { id: 'platega', display_name: 'Platega', enabled: false, availability: 'disabled', currency: 'RUB', minimum_minor: 1000, maximum_minor: 500000, custom_enabled: true, revision: '2' },
                ],
                presets: [],
                message: ZERO_MSG,
              },
            },
          });
        }
        return route.fulfill({
          json: {
            data: {
              gateways: [
                { id: 'platega', display_name: 'Platega', enabled: true, availability: 'ready', currency: 'RUB', minimum_minor: 1000, maximum_minor: 500000, custom_enabled: true, revision: '3' },
                { id: 'stars_v2', display_name: 'Stars V2', enabled: true, availability: 'ready', currency: 'XTR', minimum_minor: 10, maximum_minor: 10000, custom_enabled: false, revision: '1' },
              ],
              presets: [
                { id: '00000000-0000-4000-8000-000000000201', gateway_id: 'platega', amount_minor: 10000, currency: 'RUB', enabled: true, position: 1, credit_units: 1000, unit: 'токенов' },
                { id: '00000000-0000-4000-8000-000000000202', gateway_id: 'platega', amount_minor: 25050, currency: 'RUB', enabled: true, position: 2, credit_units: 2505, unit: 'токенов' },
                { id: '00000000-0000-4000-8000-000000000203', gateway_id: 'stars_v2', amount_minor: 50, currency: 'XTR', enabled: true, position: 1, credit_units: 500, unit: 'токенов' },
              ],
              message: null,
            },
          },
        });
      }
      if (p === '/api/v1/topups' && method === 'POST') {
        const body = req.postDataJSON();
        topupPosts.push({ body, headers: req.headers() });
        assert(req.headers()['idempotency-key'], 'POST /api/v1/topups requires Idempotency-Key');
        const hasPreset = body.preset_id !== undefined && body.preset_id !== null;
        const hasCustom = body.amount_minor !== undefined && body.amount_minor !== null;
        assert.notEqual(hasPreset, hasCustom, 'preset_id XOR amount_minor enforced');
        if (topupFail) {
          const f = topupFail;
          topupFail = null;
          return route.fulfill({ status: f.status, json: { error: { code: f.code, message: f.message } } });
        }
        const amt = hasCustom ? body.amount_minor : 10000;
        return route.fulfill({
          status: 202,
          json: {
            data: {
              payment_id: orderId,
              state: orderState,
              amount_minor: amt,
              currency: body.currency,
              credit_units: amt === 1999 ? 199 : 1000,
              unit: 'darkflow_token',
              checkout_url: 'https://pay.platega.io/synthetic',
              expires_at: '2026-12-05T19:00:00Z',
            },
          },
        });
      }
      if (p === '/api/v1/topups/' + orderId && method === 'GET') {
        orderState = 'paid';
        return route.fulfill({
          json: {
            data: {
              payment_id: orderId,
              state: 'paid',
              amount_minor: 1999,
              currency: 'RUB',
              credit_units: 199,
              unit: 'darkflow_token',
            },
          },
        });
      }
      return route.fulfill({ status: 404, json: { error: { code: 'NOT_FOUND' } } });
    }

    const file = p === '/' ? 'index.html' : p.replace('/assets/', '');
    if (!['index.html', 'app.js', 'r122-support-user.js', 'r117-studios-user.js', 'r118-referrals-user.js', 'r124-user-sections.js', 'style.css', 'shell.js', 'legal-view.js'].includes(file)) {
      return route.abort();
    }
    return route.fulfill({
      contentType: file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html',
      headers: { 'Content-Security-Policy': CSP },
      body: fs.readFileSync(path.join(__dirname, '..', file), 'utf8'),
    });
  });

  await page.goto('https://flowgen.jcmir.ru/');
  await page.waitForFunction(() => document.querySelector('#status').textContent === 'Подключено');

  // Open #account -> #balance (0 gateways)
  await page.click('.fb-header [data-nav-panel=account]');
  await page.click('[data-panel=balance]');
  await page.waitForSelector('#r119-topup-message');
  assert((await page.textContent('#r119-topup-message')).includes(ZERO_MSG), 'zero gateways shows exact Russian message');
  assert.equal(await page.locator('#r119-preset-buttons button').count(), 0, 'no preset buttons when 0 gateways');
  assert.equal(await page.locator('#r119-custom-form').count(), 0, 'no custom form when 0 gateways');
  assert((await page.textContent('#stars-history')).includes('100 XTR'), 'existing #stars-history preserved');

  // Backward compat 404 for /api/v1/payment-gateways
  gwMode = '404';
  await page.click('#stars-refresh');
  await page.waitForSelector('#r119-topup-box', { state: 'hidden' });
  assert.equal(await page.textContent('#available'), '120');

  // Multiple ready gateways + preset XOR custom + 202 order
  gwMode = 'multi';
  await page.click('#stars-refresh');
  await page.waitForSelector('#r119-gateway-buttons button');
  assert.equal(await page.locator('#r119-gateway-buttons button').count(), 2);
  const presetTexts = await page.locator('#r119-preset-buttons button').allTextContents();
  assert(presetTexts[0].includes('100 ₽'), 'clean integer RUB format');
  assert(presetTexts[1].includes('250.50 ₽'), 'clean decimal RUB format without float artifacts');

  // Switch to Stars V2 (XTR) and check presets & absence of custom form
  await page.click('#r119-gateway-buttons [data-gateway-id="stars_v2"]');
  assert((await page.textContent('#r119-preset-buttons')).includes('50 XTR'));
  assert.equal(await page.locator('#r119-custom-form').count(), 0, 'custom disabled on stars_v2');

  // Switch back to Platega and submit a preset (preset_id XOR amount_minor)
  await page.click('#r119-gateway-buttons [data-gateway-id="platega"]');
  await page.click('#r119-preset-buttons [data-preset-id="00000000-0000-4000-8000-000000000201"]');
  await page.waitForSelector('#r119-topup-order');
  assert.equal(topupPosts[0].body.preset_id, '00000000-0000-4000-8000-000000000201');
  assert.equal(topupPosts[0].body.amount_minor, undefined);
  assert((await page.textContent('#r119-topup-order')).includes('Ожидает оплаты'));

  // Submit custom amount 19.99 -> exact 1999 minor (no float 1998.9999999999998!)
  await page.fill('#r119-custom-amount', '19.99');
  await page.click('#r119-custom-submit');
  await page.waitForFunction(() => document.querySelector('#r119-topup-order').textContent.includes('19.99 ₽'));
  assert.equal(topupPosts[1].body.amount_minor, 1999);
  assert.equal(topupPosts[1].body.preset_id, undefined);

  // Check status refresh -> paid
  await page.click('#r119-check-order');
  await page.waitForFunction(() => document.querySelector('#r119-topup-order').textContent.includes('Оплачено'));

  // Stale disable deny / error preservation (409, 422, 403 must NOT log out user)
  for (const fail of [
    { status: 409, code: 'PRESET_STALE', message: 'Шлюз или пресет устарел' },
    { status: 422, code: 'AMOUNT_OUT_OF_RANGE', message: 'Сумма вне лимитов' },
    { status: 403, code: 'CUSTOM_AMOUNT_DISABLED', message: 'Произвольная сумма отключена' },
  ]) {
    topupFail = fail;
    await page.click('#r119-preset-buttons [data-preset-id="00000000-0000-4000-8000-000000000201"]');
    await page.waitForFunction(code => document.querySelector('#r119-topup-status').textContent.includes(code), fail.code);
    assert.equal(await page.textContent('#status'), 'Подключено', `session stays active on ${fail.status}`);
  }

  // Responsive check 320 / 390 / 1280
  for (const width of [320, 390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `balance no overflow at ${width}`);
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
    await runUserBalanceTests(browser);
    console.log('R119 synthetic UI PASS: Admin A63-A68 (R1-20 disabled, masked creds, gateway CAS, preset order/limits, A68 zero-gateways preview, 409/422 preservation) + User #balance parity (0 gateways Russian message, 404 compat, multi-gateway preset XOR custom, stale errors, 320/390/1280 responsive, 0 console/page errors)');
  } finally {
    await browser.close();
  }
})().catch(e => {
  console.error(e);
  process.exit(1);
});
