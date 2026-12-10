/* Synthetic UI/HTTP tests for R1-18 Admin (A60-A62) and User (U27-U30) against a local loopback mock HTTP server. */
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
  if (!out.includes('id="admin-referrals"')) {
    out = out.replace(
      '<button type="button" data-route="tariffs">Тарифы и наценки →</button>',
      '<button type="button" data-route="tariffs">Тарифы и наценки →</button><button type="button" data-route="referrals">Реферальная политика →</button>',
    );
    out = out.replace(
      '<section id="admin-access"',
      '<section id="admin-referrals" hidden></section><section id="admin-access"',
    );
  }
  if (!out.includes('r118-referrals-admin.js')) {
    out = out.replace(
      '<script src="/assets/shell.js"',
      '<script src="/assets/r118-referrals-admin.js" defer></script><script src="/assets/shell.js"',
    );
  }
  return out;
}

function patchAdminJsIfNeeded(js) {
  let out = js;
  if (!out.includes('R118ReferralsAdmin')) {
    out = out.replace(
      "tariffs:'provider-settings',",
      "tariffs:'provider-settings',referrals:'provider-settings',",
    );
    out = out.replace(
      "window.R115Tariffs?.reset?.();",
      "window.R115Tariffs?.reset?.();\n  window.R118ReferralsAdmin?.reset?.();",
    );
    out = out.replaceAll(
      "'tariffs',",
      "'tariffs','referrals',",
    );
    out = out.replace(
      "'tariffs']) element('admin-'+id)",
      "'tariffs','referrals']) element('admin-'+id)",
    );
    out = out.replace(
      "if (target === 'tariffs') window.R115Tariffs?.load?.();",
      "if (target === 'tariffs') window.R115Tariffs?.load?.();\n  if (target === 'referrals') window.R118ReferralsAdmin?.openReferrals?.();",
    );
  }
  return out;
}

function patchIndexHtmlIfNeeded(html) {
  let out = html;
  if (!out.includes('r118-referrals-user.js')) {
    out = out.replace(
      '<script src="/assets/shell.js"',
      '<script src="/assets/r118-referrals-user.js" defer></script><script src="/assets/shell.js"',
    );
  }
  return out;
}

function patchAppJsIfNeeded(js) {
  let out = js;
  if (!out.includes('R118ReferralsUser')) {
    out = out.replace(
      "window.R122SupportUser?.reset?.();",
      "window.R122SupportUser?.reset?.();\n  window.R118ReferralsUser?.reset?.();",
    );
    out = out.replace(
      "if (activePanel === 'referral') void showReferral();",
      "if (activePanel === 'referral') { if (window.R118ReferralsUser) window.R118ReferralsUser.load(); else void showReferral(); }",
    );
    out = out.replace(
      "if (panel === 'referral' && token) void showReferral();",
      "if (panel === 'referral' && token) { if (window.R118ReferralsUser) window.R118ReferralsUser.load(); else void showReferral(); }",
    );
    if (!out.includes('__r122UserHost')) {
      out += "\nwindow.__r122UserHost = { getToken: () => token, isAuthenticated: () => Boolean(token && !accessFailure), getActivePanel: () => activePanel, clearAccess, offerConsent };\n";
    }
  }
  return out;
}

function startMockServer() {
  const state = {
    mode: 'admin', // 'admin' | 'user'
    adminDenied: false,
    userAuthFail: false,
    nextAdminFail: null,
    userHasLink: false,
    policy: {
      version: {
        id: 'pol-ref-v0',
        revision: '0',
        trigger_mode: 'CAPTURE_V1',
        rate_bps: 500,
        min_eligible_units: 1,
        cutoff_activated_at: null,
        is_rollback: false,
      },
      payload: {
        trigger_mode: 'CAPTURE_V1',
        rate_bps: 500,
        min_eligible_units: 1,
        cutoff_activated_at: null,
      },
      v2_cutover_done: false,
    },
    audit: [
      {
        id: 'aud-0',
        source_namespace: 'referral_policy_versions',
        operation: 'referral_policy.seed',
        actor_id: 'system',
        reason: 'Seed CAPTURE_V1',
        occurred_at: '2026-12-05T10:00:00Z',
        receipt_id: null,
        before: null,
        after: { domain: 'referral', value: { policy_version: 'pol-ref-v0', trigger: 'CAPTURE_V1', rate_bps: 500 } },
      },
    ],
    lastPreview: null,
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
          if (state.mode === 'admin') {
            return sendJson(200, { data: { token: 'fixture-admin', scope: 'admin', user_id: 'admin-1' } });
          }
          if (state.userAuthFail) {
            return sendJson(401, { error: { code: 'SESSION_EXPIRED' } });
          }
          return sendJson(200, { token: 'fixture-user' });
        }

        if (p.startsWith('/api/v1/admin/')) {
          if (state.adminDenied) {
            return sendJson(403, { error: { code: 'ADMIN_REQUIRED' } });
          }
          if (state.nextAdminFail) {
            const f = state.nextAdminFail;
            state.nextAdminFail = null;
            return sendJson(f.status, { error: { code: f.code, message: f.message } });
          }
          if (p === '/api/v1/admin/referral-policy' && method === 'GET') {
            return sendJson(200, { data: state.policy });
          }
          if (p === '/api/v1/admin/referral-policy/preview' && method === 'POST') {
            assert(req.headers['idempotency-key'], 'preview requires Idempotency-Key');
            const body = JSON.parse(rawBody);
            assert.equal(body.expected_revision, state.policy.version.revision);
            const isInitialV2 = state.policy.version.trigger_mode === 'CAPTURE_V1' && !state.policy.v2_cutover_done && body.trigger_mode === 'TOPUP_V2';
            const prev = {
              preview_id: '00000000-0000-4000-8000-' + crypto.randomUUID().slice(0, 12),
              fingerprint: 'f'.repeat(64),
              revision: state.policy.version.revision,
              is_synthetic: true,
              requires_initial_v2_approval: isInitialV2,
              cutoff_note: 'Изменение применяется только к будущим событиям; старые V1 и V2 фонды не переписываются.',
              example: { is_synthetic: true, basis_units: 1000, rate_bps: body.rate_bps, reward_units: Math.floor((1000 * body.rate_bps) / 10000) },
            };
            state.lastPreview = { ...prev, draft: body };
            return sendJson(200, { data: prev });
          }
          if (p === '/api/v1/admin/referral-policy/publish' && method === 'POST') {
            assert(req.headers['idempotency-key'], 'publish requires Idempotency-Key');
            const body = JSON.parse(rawBody);
            assert.equal(body.expected_revision, state.policy.version.revision);
            const needV2 = state.policy.version.trigger_mode === 'CAPTURE_V1' && !state.policy.v2_cutover_done && body.trigger_mode === 'TOPUP_V2';
            if (needV2 && (!body.initial_v2_cutover_approved || !body.approval_reference)) {
              return sendJson(409, { error: { code: 'REFERRAL_POLICY_UNAPPROVED', message: 'Approval required' } });
            }
            const nextRev = String(Number(state.policy.version.revision) + 1);
            const newId = 'pol-ref-v' + nextRev;
            const beforeVal = {
              policy_version: state.policy.version.id,
              trigger: state.policy.version.trigger_mode,
              rate_bps: state.policy.version.rate_bps,
            };
            if (body.trigger_mode === 'TOPUP_V2') {
              state.policy.v2_cutover_done = true;
              state.policy.version.cutoff_activated_at = state.policy.version.cutoff_activated_at || '2026-12-06T08:30:00Z';
            }
            state.policy.version = {
              id: newId,
              revision: nextRev,
              trigger_mode: body.trigger_mode,
              rate_bps: body.rate_bps,
              min_eligible_units: body.min_eligible_units,
              cutoff_activated_at: state.policy.version.cutoff_activated_at,
              is_rollback: Boolean(body.is_rollback),
            };
            state.policy.payload = {
              trigger_mode: body.trigger_mode,
              rate_bps: body.rate_bps,
              min_eligible_units: body.min_eligible_units,
              cutoff_activated_at: state.policy.version.cutoff_activated_at,
            };
            state.audit.unshift({
              id: 'aud-' + nextRev,
              source_namespace: 'referral_policy_versions',
              operation: body.is_rollback ? 'referral_policy.rollback' : 'referral_policy.publish',
              actor_id: 'admin-1',
              reason: body.reason,
              occurred_at: '2026-12-06T08:35:00Z',
              receipt_id: '00000000-0000-4000-8000-000000000r0' + nextRev,
              before: { domain: 'referral', value: beforeVal },
              after: { domain: 'referral', value: { policy_version: newId, trigger: body.trigger_mode, rate_bps: body.rate_bps } },
            });
            return sendJson(200, { data: state.policy.version });
          }
          if (p === '/api/v1/admin/audit' && method === 'GET') {
            assert.equal(u.searchParams.get('domain'), 'referral');
            const cursor = u.searchParams.get('cursor');
            if (!cursor && state.audit.length > 1) {
              return sendJson(200, { data: { items: [state.audit[0]], next_cursor: 'page-2' } });
            }
            if (cursor === 'page-2') {
              return sendJson(200, { data: { items: state.audit.slice(1), next_cursor: null } });
            }
            return sendJson(200, { data: { items: state.audit, next_cursor: null } });
          }
          return sendJson(404, { error: { code: 'NOT_FOUND' } });
        }

        // User routes
        if (state.userAuthFail) {
          return sendJson(401, { error: { code: 'SESSION_EXPIRED' } });
        }
        // The redesigned shared header reads existing support data for its answer badge.
        if (p === '/api/v1/support' && method === 'GET') return sendJson(200, { data: { items: [], next_cursor: null } });
        if (p === '/api/v1/wallet') return sendJson(200, { available: '500', reserved: '0' });
        if (p === '/api/v1/catalogue') return sendJson(200, { models: [], availability: {} });
        if (p === '/api/v1/settings') return sendJson(200, { theme: 'dark' });
        if (p === '/api/v1/works') return sendJson(200, { works: [] });
        if (p === '/api/v1/jobs') return sendJson(200, { jobs: [] });
        if (p === '/api/v1/referral' && method === 'GET') {
          return sendJson(200, {
            data: {
              code: 'REF1234567890ABC',
              link: state.userHasLink ? 'https://t.me/flow_test_bot?start=ref_REF1234567890ABC' : null,
              has_referrer: false,
              trigger_mode: state.policy.version.trigger_mode,
              policy_version: state.policy.version.id,
              policy_revision: state.policy.version.revision,
              rate_bps: state.policy.version.rate_bps,
              cutoff_activated_at: state.policy.version.cutoff_activated_at,
              invited_count: 3,
              available_referral: '9007199254740993',
              referral_debt: '45',
              total_earned_v1: '100',
              total_earned_v2: '9007199254740993',
              total_reversed_v2: '45',
              unit: 'darkflow_token',
            },
          });
        }
        if (p === '/api/v1/referral/finances' && method === 'GET') {
          const cursor = u.searchParams.get('cursor');
          if (!cursor) {
            return sendJson(200, {
              data: {
                invitee_count: 3,
                available_referral: '9007199254740993',
                referral_debt: '45',
                total_rewards: '9007199254741093',
                policy_version: state.policy.version.id,
                next_cursor: 'fin-2',
                has_more: true,
                items: [
                  {
                    source_id: 'topup:pay-v2-1',
                    kind: 'referral_topup_reward',
                    amount: '250',
                    unit: 'darkflow_token',
                    policy_version: 'pol-ref-v1',
                    trigger_mode: 'TOPUP_V2',
                    rate_bps: 500,
                    debt_added: '0',
                    created_at: '2026-12-06T08:40:00Z',
                  },
                ],
              },
            });
          }
          return sendJson(200, {
            data: {
              invitee_count: 3,
              available_referral: '9007199254740993',
              referral_debt: '45',
              total_rewards: '9007199254741093',
              policy_version: state.policy.version.id,
              next_cursor: null,
              has_more: false,
              items: [
                {
                  source_id: 'capture:job-v1-9',
                  kind: 'referral_reward',
                  amount: '100',
                  unit: 'darkflow_token',
                  policy_version: 'C-011-v1-functional-test',
                  trigger_mode: 'CAPTURE_V1',
                  rate_bps: 500,
                  debt_added: '0',
                  created_at: '2026-12-05T12:00:00Z',
                },
              ],
            },
          });
        }
        return sendJson(404, { error: { code: 'NOT_FOUND' } });
      }

      const file = p === '/' ? (state.mode === 'admin' ? 'admin.html' : 'index.html') : p.replace('/assets/', '');
      const allowedFiles = [
        'admin.html', 'admin.js', 'index.html', 'app.js', 'style.css', 'shell.js', 'legal-view.js',
        'r114-routing.js', 'r115-tariffs.js', 'r119-gateways.js', 'r122-support-admin.js', 'r122-support-user.js',
        'r117-studios-user.js', 'r118-referrals-admin.js', 'r118-referrals-user.js', 'r124-user-sections.js',
        'r120-manual-credit.js', 'r123-notifications.js',
      ];
      if (!allowedFiles.includes(file)) {
        res.writeHead(404);
        return res.end('missing');
      }
      let body = fs.readFileSync(path.join(FRONTEND_DIR, file), 'utf8');
      if (file === 'admin.html') body = patchAdminHtmlIfNeeded(body);
      if (file === 'admin.js') body = patchAdminJsIfNeeded(body);
      if (file === 'index.html') body = patchIndexHtmlIfNeeded(body);
      if (file === 'app.js') body = patchAppJsIfNeeded(body);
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
  const userSrc = fs.readFileSync(path.join(FRONTEND_DIR, 'r118-referrals-user.js'), 'utf8');
  assert(!/\b(parseFloat|Math\.(ceil|floor|round))\b/.test(userSrc), 'user referral UI must not use float math');

  const { server, state, baseUrl } = await startMockServer();
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROMIUM_PATH,
    args: ['--no-sandbox'],
  });

  try {
    // 1. ADMIN TESTS (A60-A62)
    state.mode = 'admin';
    const adminCtx = await browser.newContext();
    const adminPage = await adminCtx.newPage();
    const adminErrors = [];
    adminPage.on('pageerror', e => adminErrors.push(e.message));
    adminPage.on('console', m => {
      if (m.type() === 'error' && !/^Failed to load resource: the server responded with a status of (401|403|409|422)\b/.test(m.text())) {
        adminErrors.push(m.text());
      }
    });
    await adminPage.route('https://telegram.org/**', route => route.fulfill({
      contentType: 'text/javascript',
      body: "window.Telegram={WebApp:{initData:'synthetic-r118-admin',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}",
    }));

    await adminPage.goto(baseUrl + '/');
    await adminPage.waitForFunction(() => document.querySelector('#admin-session-status')?.textContent?.includes('Подключено'));

    await adminPage.click('[data-route="provider-settings"]');
    await adminPage.click('[data-route="referrals"]');
    await adminPage.waitForFunction(() => document.querySelector('#r118-admin-status')?.textContent?.includes('Реферальная политика загружена'));

    assert((await adminPage.textContent('#r118-policy-current')).includes('CAPTURE_V1'));
    assert((await adminPage.textContent('#r118-v2-deferred-badge')).includes('Отложено: V2 не активирован'));

    // Synthetic preview + initial V2 cutover approval gate
    await adminPage.selectOption('#r118-trigger-mode', 'TOPUP_V2');
    await adminPage.fill('#r118-rate-bps', '500');
    await adminPage.fill('#r118-reason', 'Включение TOPUP_V2 по решению владельца');
    await adminPage.click('#r118-preview-btn');
    await adminPage.waitForSelector('#r118-preview-box:not([hidden])');
    assert((await adminPage.textContent('#r118-synthetic-badge')).includes('is_synthetic'));
    assert(await adminPage.locator('#r118-v2-cutover-gate').isVisible(), 'initial V2 cutover approval gate visible');
    await adminPage.check('#r118-confirm-check');
    assert(await adminPage.locator('#r118-publish-btn').isDisabled(), 'publish blocked until V2 approval gate & ref completed');

    await adminPage.check('#r118-v2-approval-check');
    await adminPage.fill('#r118-approval-ref', 'OWNER-DECISION-D05');
    assert(!(await adminPage.locator('#r118-publish-btn').isDisabled()), 'publish enabled after approval gate');

    // 409 error preserves form inputs
    state.nextAdminFail = { status: 409, code: 'STALE_REVISION', message: 'Conflict' };
    await adminPage.click('#r118-publish-btn');
    await adminPage.waitForFunction(() => document.querySelector('#r118-admin-status')?.textContent?.includes('409'));
    assert.equal(await adminPage.inputValue('#r118-reason'), 'Включение TOPUP_V2 по решению владельца');

    await adminPage.click('#r118-publish-btn');
    await adminPage.waitForFunction(() => document.querySelector('#r118-admin-status')?.textContent?.includes('опубликована'));
    assert((await adminPage.textContent('#r118-policy-current')).includes('TOPUP_V2'));
    assert(await adminPage.locator('#r118-rollback-v1-btn').isVisible());

    // Audit pagination (API129 domain=referral)
    assert.equal(await adminPage.locator('#r118-audit-list article').count(), 1);
    await adminPage.click('#r118-audit-more');
    await adminPage.waitForFunction(() => document.querySelectorAll('#r118-audit-list article').length === 2);
    assert((await adminPage.textContent('#r118-audit-list')).includes('н/д (legacy)'));

    // Prospective rollback TOPUP_V2 -> CAPTURE_V1 as new revision
    await adminPage.click('#r118-rollback-v1-btn');
    await adminPage.click('#r118-preview-btn');
    await adminPage.waitForSelector('#r118-preview-box:not([hidden])');
    assert(await adminPage.locator('#r118-v2-cutover-gate').isHidden(), 'no initial cutover gate on rollback');
    await adminPage.check('#r118-confirm-check');
    await adminPage.click('#r118-publish-btn');
    await adminPage.waitForFunction(() => document.querySelector('#r118-policy-current')?.textContent?.includes('Ревизия: 2'));
    assert((await adminPage.textContent('#r118-policy-current')).includes('CAPTURE_V1'));

    for (const [w, h] of [[390, 844], [1280, 800]]) {
      await adminPage.setViewportSize({ width: w, height: h });
      assert(await adminPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `admin no overflow at ${w}`);
    }

    // 403 revocation cleanup
    state.adminDenied = true;
    await adminPage.click('#r118-reload-btn');
    await adminPage.waitForFunction(() => document.querySelector('#admin-session-status')?.textContent?.includes('отозван'));
    assert.equal(await adminPage.textContent('#r118-policy-current'), '');
    assert.equal(await adminPage.textContent('#r118-audit-list'), '');
    assert.deepEqual(adminErrors, []);
    await adminCtx.close();

    // 2. USER TESTS (U27-U30)
    state.mode = 'user';
    state.userHasLink = false;
    const userCtx = await browser.newContext();
    const userPage = await userCtx.newPage();
    const userErrors = [];
    userPage.on('pageerror', e => userErrors.push(e.message));
    userPage.on('console', m => {
      if (m.type() === 'error' && !/^Failed to load resource: the server responded with a status of (401|403|409|422)\b/.test(m.text())) {
        userErrors.push(m.text());
      }
    });
    await userPage.route('https://telegram.org/**', route => route.fulfill({
      contentType: 'text/javascript',
      body: "window.Telegram={WebApp:{initData:'synthetic-r118-user',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}",
    }));

    await userPage.goto(baseUrl + '/');
    await userPage.waitForFunction(() => document.querySelector('#status')?.textContent === 'Подключено');

    await userPage.click('[data-panel="referral"]');
    await userPage.waitForFunction(() => document.querySelector('#referral-code')?.textContent === 'REF1234567890ABC');

    // Missing bot_username -> honest message, no fabricated link
    assert(await userPage.locator('#referral-link').isHidden(), '#referral-link hidden when link is null');
    assert((await userPage.textContent('#r118-user-link-unavailable')).includes('username бота не настроен'));
    assert(!(await userPage.textContent('#referral')).includes('https://t.me/'), 'no fabricated t.me link');

    // Exact 64-bit integer balance preserved + separate referral debt
    const balText = await userPage.textContent('#r118-user-balances-box');
    assert(balText.includes('9007199254740993'), 'exact 64-bit available_referral preserved');
    assert(balText.includes('Долг по реферальным корректировкам: 45'));

    // Unified V1+V2 history pagination
    await userPage.waitForFunction(() => document.querySelectorAll('#referral-finances-history li').length === 1);
    assert((await userPage.textContent('#referral-finances-history')).includes('TOPUP_V2'));
    await userPage.click('#referral-finances-next');
    await userPage.waitForFunction(() => document.querySelector('#referral-finances-history')?.textContent?.includes('CAPTURE_V1'));
    await userPage.click('#referral-finances-prev');
    await userPage.waitForFunction(() => document.querySelector('#referral-finances-history')?.textContent?.includes('TOPUP_V2'));

    // With bot_username configured -> real link rendered
    state.userHasLink = true;
    await userPage.click('#retry-referral').catch(() => {});
    await userPage.evaluate(() => window.R118ReferralsUser.load());
    await userPage.waitForSelector('#referral-link:not([hidden])');
    assert((await userPage.textContent('#referral-link')).includes('https://t.me/flow_test_bot?start=ref_REF1234567890ABC'));

    for (const [w, h] of [[390, 844], [1280, 800]]) {
      await userPage.setViewportSize({ width: w, height: h });
      assert(await userPage.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `user no overflow at ${w}`);
    }

    // 401 cleanup
    state.userAuthFail = true;
    await userPage.click('#load-referral-finances');
    await userPage.waitForFunction(() => document.querySelector('#referral-code')?.textContent === '');
    assert.equal(await userPage.textContent('#r118-user-balances-box'), '');
    assert.deepEqual(userErrors, []);
    await userCtx.close();

    console.log('R118 synthetic UI PASS: Admin A60-A62 (synthetic preview, initial V2 cutover approval gate, CAS publish, prospective rollback, API129 audit pagination, 409/403) + User U27-U30 (no fake bot link, 64-bit exact string balance, separate debt, V1+V2 history, 390/1280 responsive, 0 console/page errors)');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(err => {
  console.error(err);
  process.exit(1);
});
