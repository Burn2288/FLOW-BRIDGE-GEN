/* Synthetic UI/HTTP AT-UI tests for R1-24 User Sections (U01-U04, U20, U24-U26, U35-U38).
 * Every request goes to a local ephemeral 127.0.0.1 HTTP server; Telegram SDK is intercepted synthetically.
 */
const { chromium } = require('playwright');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');

const FRONTEND_DIR = path.resolve(__dirname, '..');
const CSP = "default-src 'none'; script-src 'self' https://telegram.org; style-src 'self'; connect-src 'self'; img-src 'self' blob:";
const VIEWPORTS = [
  { width: 320, height: 640 },
  { width: 360, height: 740 },
  { width: 390, height: 844 },
  { width: 430, height: 932 },
  { width: 1280, height: 800 },
];

function startMockServer(state) {
  const server = http.createServer((req, res) => {
    const chunks = [];
    req.on('data', c => chunks.push(c));
    req.on('end', () => {
      const rawBody = Buffer.concat(chunks).toString('utf8');
      const u = new URL(req.url, 'http://127.0.0.1');
      const p = u.pathname;
      const method = req.method;

      const sendJson = (status, data) => {
        res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
        res.end(JSON.stringify(data));
      };

      if (!p.startsWith('/api/')) {
        const file = p === '/' ? 'index.html' : p.replace(/^\/assets\//, '');
        const allowed = [
          'index.html', 'style.css', 'shell.js', 'legal-view.js', 'app.js',
          'r124-user-sections.js', 'r122-support-user.js', 'r117-studios-user.js', 'r118-referrals-user.js',
        ];
        if (!allowed.includes(file)) {
          res.writeHead(404);
          res.end('Not found');
          return;
        }
        const full = path.join(FRONTEND_DIR, file);
        const body = fs.readFileSync(full, 'utf8');
        const ctype = file.endsWith('.js')
          ? 'text/javascript; charset=utf-8'
          : file.endsWith('.css')
            ? 'text/css; charset=utf-8'
            : 'text/html; charset=utf-8';
        res.writeHead(200, { 'Content-Type': ctype, 'Content-Security-Policy': CSP });
        res.end(body);
        return;
      }

      state.apiCalls.push({ method, path: p, search: u.search });
      assert(!p.startsWith('/api/v1/admin/'), 'User Mini App must never call admin APIs: ' + p);

      if (p === '/api/v1/session' && method === 'POST') {
        return sendJson(200, { token: 'synthetic-r124-user-token', expires_in: 3600 });
      }

      if (p === '/api/v1/wallet' && method === 'GET') {
        if (state.walletOutage) {
          return sendJson(503, { error: { code: 'WALLET_UNAVAILABLE', message: 'Кошелёк временно недоступен' } });
        }
        return sendJson(200, {
          data: {
            mode: 'live',
            available: '1250',
            reserved: '40',
            payment_debt: '0',
            referral_debt: '15',
            unit: 'darkflow_token',
          },
        });
      }

      if (p === '/api/v1/wallet/history' && method === 'GET') {
        const mode = u.searchParams.get('mode') || '';
        const kind = u.searchParams.get('kind') || '';
        const cursor = u.searchParams.get('cursor') || '';
        state.historyQueries.push({ mode, kind, cursor });

        if (kind === 'demo_grant' && mode === 'live') {
          return sendJson(200, { data: { items: [], next_cursor: null, has_more: false } });
        }

        const allItems = state.historyItems.filter(it => (!mode || it.mode === mode) && (!kind || it.kind === kind));
        if (!cursor) {
          const page1 = allItems.slice(0, 3);
          const next = allItems.length > 3 ? 'cur-page-2' : null;
          return sendJson(200, { data: { items: page1, next_cursor: next, has_more: Boolean(next) } });
        }
        if (cursor === 'cur-page-2') {
          const page2 = allItems.slice(3, 6);
          return sendJson(200, { data: { items: page2, next_cursor: null, has_more: false } });
        }
        return sendJson(200, { data: { items: [], next_cursor: null, has_more: false } });
      }

      const detailMatch = p.match(/^\/api\/v1\/wallet\/history\/([^/]+)$/);
      if (detailMatch && method === 'GET') {
        const id = decodeURIComponent(detailMatch[1]);
        const found = state.historyItems.find(it => it.ledger_id === id);
        if (!found) {
          return sendJson(404, { error: { code: 'NOT_FOUND', message: 'Операция не найдена' } });
        }
        // Include extra decoy fields in server JSON to verify UI strictly displays ONLY the U25 allowlisted fields.
        return sendJson(200, {
          data: {
            ledger_id: found.ledger_id,
            label: found.label,
            signed_amount: found.signed_amount,
            unit: found.unit,
            source_ref: found.source_ref,
            created_at: found.created_at,
            before: '999999',
            after: '888888',
            compensations: [{ id: 'invented-comp' }],
          },
        });
      }

      if (p === '/api/v1/profile' && method === 'GET') {
        return sendJson(200, {
          data: {
            telegram_id: '777000111',
            display_name: state.profileWithoutName ? null : 'Анна Пилотова',
            terms_accepted: true,
            consent_current: true,
            documents: {
              version: 'v2026.12',
              terms: 'Текст соглашения.',
              privacy: 'Текст политики.',
              documents: [
                { kind: 'terms', version_id: 'terms-v2', hash: 'aaaa1111bbbb2222' },
                { kind: 'privacy', version_id: 'priv-v2', hash: 'cccc3333dddd4444' },
              ],
            },
          },
        });
      }

      if (p === '/api/v1/settings') {
        if (method === 'PUT') {
          const body = JSON.parse(rawBody || '{}');
          state.theme = body.theme;
        }
        return sendJson(200, { theme: state.theme });
      }

      if (p === '/api/v1/legal/terms' && method === 'GET') {
        return sendJson(200, {
          data: {
            kind: 'terms',
            title: 'Пользовательское соглашение',
            version_id: 'terms-v2',
            hash: 'aaaa1111bbbb2222cccc3333dddd4444',
            effective_at: '2026-12-01T00:00:00Z',
            sanitized_html: '<p>Актуальное пользовательское соглашение FLOW BRIDGE.</p>',
          },
        });
      }

      if (p === '/api/v1/legal/privacy' && method === 'GET') {
        return sendJson(200, {
          data: {
            kind: 'privacy',
            title: 'Политика конфиденциальности',
            version_id: 'priv-v2',
            hash: 'eeee5555ffff66667777888899990000',
            effective_at: '2026-12-01T00:00:00Z',
            sanitized_html: '<p>Политика обработки персональных данных FLOW BRIDGE.</p>',
          },
        });
      }

      if (p === '/api/v1/help' && method === 'GET') {
        return sendJson(200, {
          data: {
            title: 'Помощь и правила тестового этапа',
            stage: 'FUNCTIONAL_TEST',
            version: 'help-2026.12',
            summary: 'Тестовый стенд работает исключительно на уровне FUNCTIONAL_TEST.',
            boundaries: [
              'Реальные платежи и платные вызовы провайдеров отключены.',
              'Баланс и история операций отражают тестовый контур darkflow_token.',
              'При неизвестном исходе подтверждения не повторяются автоматически.',
            ],
          },
        });
      }

      if (p === '/api/v1/catalogue') return sendJson(200, { models: [], availability: {}, studios: [] });
      if (p === '/api/v1/works') return sendJson(200, { works: [], items: u.searchParams.get('kind') === 'image' ? state.recentItems || [] : [], next_cursor: null });
      if (p === '/api/v1/jobs') return sendJson(200, { jobs: [] });
      if (p === '/api/v1/support') return sendJson(200, { data: { items: [], next_cursor: null } });
      if (p === '/api/v1/referral') return sendJson(200, { code: 'REF-124', has_referrer: false });

      return sendJson(404, { error: { code: 'NOT_FOUND', message: 'Не найдено' } });
    });
  });

  return new Promise(resolve => {
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({ server, baseUrl: `http://127.0.0.1:${addr.port}` });
    });
  });
}

function buildState(overrides = {}) {
  return {
    walletOutage: false,
    profileWithoutName: false,
    theme: 'dark',
    apiCalls: [],
    historyQueries: [],
    historyItems: [
      {
        ledger_id: '00000000-0000-4000-8000-000000000101',
        kind: 'paid',
        mode: 'live',
        label: 'Пополнение баланса',
        signed_amount: '+1000',
        unit: 'darkflow_token',
        source_ref: 'payment:pay-101',
        created_at: '2026-12-06T12:00:00Z',
      },
      {
        ledger_id: '00000000-0000-4000-8000-000000000102',
        kind: 'manual_credit',
        mode: 'live',
        label: 'Промо-начисление',
        signed_amount: '+200',
        unit: 'darkflow_token',
        source_ref: 'manual:mc-102',
        created_at: '2026-12-06T11:30:00Z',
      },
      {
        ledger_id: '00000000-0000-4000-8000-000000000103',
        kind: 'referral_reward',
        mode: 'live',
        label: 'Реферальная награда',
        signed_amount: '+50',
        unit: 'darkflow_token',
        source_ref: 'referral:ref-103',
        created_at: '2026-12-06T11:00:00Z',
      },
      {
        ledger_id: '00000000-0000-4000-8000-000000000104',
        kind: 'task_capture',
        mode: 'live',
        label: 'Списание за генерацию',
        signed_amount: '-30',
        unit: 'darkflow_token',
        source_ref: 'task:job-104',
        created_at: '2026-12-06T10:30:00Z',
      },
      {
        ledger_id: '00000000-0000-4000-8000-000000000105',
        kind: 'demo_grant',
        mode: 'demo',
        label: 'Демо-грант',
        signed_amount: '+100',
        unit: 'darkflow_token',
        source_ref: 'demo:grant-105',
        created_at: '2026-12-06T10:00:00Z',
      },
    ],
    ...overrides,
  };
}

async function setupBrowserPage(browser, baseUrl) {
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', err => errors.push('pageerror: ' + err.message));
  page.on('console', msg => {
    if (msg.type() === 'error' && !/^Failed to load resource: the server responded with a status of (404|503)\b/.test(msg.text())) {
      errors.push('console.error: ' + msg.text());
    }
  });
  await page.route('https://telegram.org/**', route => route.fulfill({
    contentType: 'text/javascript; charset=utf-8',
    body: "window.fixtureBack={visible:false,callback:null};window.Telegram={WebApp:{initData:'synthetic-r124-auth',ready(){},onEvent(){},isVersionAtLeast(){return false;},safeAreaInset:{top:8,bottom:12,left:0,right:0},contentSafeAreaInset:{top:12,bottom:8,left:0,right:0},BackButton:{show(){fixtureBack.visible=true},hide(){fixtureBack.visible=false},onClick(fn){fixtureBack.callback=fn}}}};",
  }));
  await page.goto(baseUrl + '/');
  return { context, page, errors };
}

async function assertNoOverflow(page, label) {
  for (const vp of VIEWPORTS) {
    await page.setViewportSize(vp);
    const ok = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
    assert(ok, `Horizontal overflow at ${vp.width}x${vp.height} on ${label}`);
  }
}

async function runWalletOutageCheck(browser) {
  const state = buildState({ walletOutage: true });
  const { server, baseUrl } = await startMockServer(state);
  try {
    const { context, page, errors } = await setupBrowserPage(browser, baseUrl);
    await page.waitForSelector('#retry-startup:not([hidden])');
    const homeWalletText = await page.textContent('#r124-home-wallet');
    assert(homeWalletText.includes('Не удалось загрузить'), 'U03 outage must show Не удалось загрузить');
    assert(!/\b0\b/.test(homeWalletText), 'U03 outage must NEVER show 0');
    assert.equal(await page.textContent('#available'), 'Не удалось загрузить');
    assert.equal(await page.textContent('#reserved'), 'Не удалось загрузить');

    // Also test U20 account outage directly when logged in
    state.walletOutage = false;
    await page.reload();
    await page.waitForFunction(() => document.querySelector('#status').textContent === 'Подключено');
    state.walletOutage = true;
    await page.click('.fb-header [data-nav-panel="account"]');
    await page.waitForFunction(() => document.querySelector('#r124-account-card').textContent.includes('Не удалось загрузить'));
    const acctAvail = await page.textContent('#r124-account-available');
    const acctRes = await page.textContent('#r124-account-reserved');
    assert.equal(acctAvail, 'Не удалось загрузить');
    assert.equal(acctRes, 'Не удалось загрузить');
    assert.deepEqual(errors, []);
    await context.close();
  } finally {
    server.close();
  }
}

async function runFullWalkthrough(browser) {
  const state = buildState({recentItems: [1,2,3].map(id => ({id,kind:'image',excerpt:'Synthetic project '+id,created_at:'2026-12-12T10:00:00Z'}))});
  const { server, baseUrl } = await startMockServer(state);
  try {
    const { context, page, errors } = await setupBrowserPage(browser, baseUrl);
    await page.waitForFunction(() => document.querySelector('#status').textContent === 'Подключено');

    // Verify the approved two Home shortcuts, zero admin controls, and retained routes
    assert.equal(await page.locator('#home .section-card').count(), 2, 'two approved Home shortcuts');
    assert.equal(await page.getByRole('button', { name: 'Администрирование', exact: true }).count(), 0, 'zero admin controls in user app');
    assert.equal(await page.locator('#administration:visible').count(), 0);
    await assertNoOverflow(page, 'home');

    assert.deepEqual(await page.locator('#home .section-card strong').allTextContents(), ['Пригласить друга', 'Мастерская монтажа']);
    assert((await page.textContent('#r124-home-wallet')).includes('1250 ток.'));
    assert(!(await page.textContent('#r124-home-wallet')).includes('₽'), 'tokens must not become rubles');
    await page.locator('[data-hero-slide="1"]').click();
    assert.equal(await page.textContent('#home-title'), 'Воплощай идеи в жизнь');
    assert.equal(await page.locator('#fb-home-hero-art svg').getAttribute('data-theme'), 'video');
    async function swipe(dx, dy = 0) {
      return page.locator('#fb-home-banner-col').evaluate((banner, {dx, dy}) => {
        const start = new Touch({identifier:1,target:banner,clientX:150,clientY:100});
        const end = new Touch({identifier:1,target:banner,clientX:150+dx,clientY:100+dy});
        banner.dispatchEvent(new TouchEvent('touchstart',{touches:[start],bubbles:true}));
        const event = new TouchEvent('touchend',{touches:[],changedTouches:[end],bubbles:true,cancelable:true});
        banner.dispatchEvent(event);
        return event.defaultPrevented;
      }, {dx,dy});
    }
    assert.equal(await swipe(-80), false, 'swipe never cancels native scrolling');
    assert.equal(await page.locator('#fb-home-hero-art svg').getAttribute('data-theme'), 'sound');
    await swipe(80);
    assert.equal(await page.locator('#fb-home-hero-art svg').getAttribute('data-theme'), 'video');
    await swipe(40,100);
    assert.equal(await page.locator('#fb-home-hero-art svg').getAttribute('data-theme'), 'video', 'vertical gesture does not change slide');
    await page.locator('[data-hero-slide="0"]').click();
    await page.locator('[data-hero-slide="0"]').press('ArrowLeft');
    assert.equal(await page.locator('#fb-home-hero-art svg').getAttribute('data-theme'), 'sound', 'keyboard wraps');
    await page.locator('[data-hero-slide="0"]').click();
    await page.locator('#fb-home-workshop').click();
    await page.waitForSelector('#unavailable:not([hidden])');
    assert((await page.textContent('#r124-unavailable-card')).includes('ещё не реализована'));
    await page.locator('#r124-unavailable-home').click();
    await page.locator('#home [data-panel="referral"]').click();
    await page.waitForSelector('#referral:not([hidden])');
    await page.evaluate(() => fixtureBack.callback());

    await page.setViewportSize({width:390,height:844});
    const geometry = await page.locator('#fb-home-recent-list .fb-recent-open').evaluateAll(rows => rows.map(row => {
      const thumb = row.querySelector('.fb-recent-thumb').getBoundingClientRect();
      const meta = row.querySelector('.fb-recent-meta').getBoundingClientRect();
      return {horizontal:meta.x >= thumb.right, height:row.getBoundingClientRect().height};
    }));
    assert.equal(geometry.length, 3);
    assert(geometry.every(row => row.horizontal && row.height <= 52), 'three compact horizontal project rows');
    const walletBottom = await page.locator('#r124-home-wallet').evaluate(el => el.getBoundingClientRect().bottom);
    const navTop = await page.locator('.fb-bottom-nav').evaluate(el => el.getBoundingClientRect().top);
    assert(walletBottom <= navTop, 'wallet visible above navigation at 390x844');
    if (process.env.HOME_PREVIEW_PATH) await page.screenshot({path:process.env.HOME_PREVIEW_PATH,fullPage:true});

    // Keyboard focusable control check
    await page.locator('.fb-header [data-nav-panel="account"]').focus();
    assert(await page.evaluate(() => document.activeElement?.dataset?.navPanel === 'account'), 'home card focusable by keyboard');

    // Check nested library reachability + BackButton
    await page.click('.fb-bottom-nav [data-nav-panel="studio"]');
    assert(await page.evaluate(() => fixtureBack.visible), 'BackButton shown on studio');
    await page.click('#studio [data-panel="work-library"]');
    await page.waitForSelector('#work-library:not([hidden])');
    await page.evaluate(() => fixtureBack.callback());
    await page.waitForSelector('#studio:not([hidden])');
    await page.evaluate(() => fixtureBack.callback());
    await page.waitForSelector('#home:not([hidden])');
    assert(!(await page.evaluate(() => fixtureBack.visible)), 'BackButton hidden at home');

    // U20: Account card shows available, reserved, debt separately + consent + observed name
    await page.click('.fb-header [data-nav-panel="account"]');
    await page.waitForSelector('#r124-account-available');
    const acctText = await page.textContent('#r124-account-card');
    assert(acctText.includes('1250 darkflow_token'), 'U20 available shown with darkflow_token');
    assert(acctText.includes('40 darkflow_token'), 'U20 reserved shown with darkflow_token');
    assert(acctText.includes('15 darkflow_token'), 'U20 debt shown separately with darkflow_token');
    assert(acctText.includes('Анна Пилотова'), 'U20 shows observed name');
    assert(acctText.includes('актуально'), 'U20 shows consent status');
    await assertNoOverflow(page, 'account');

    // U24: History list, kind distinctions, filter, pagination, empty state
    await page.click('#account [data-panel="history"]');
    await page.waitForSelector('#r124-history-list li');
    const page1Text = await page.textContent('#r124-history-list');
    assert(page1Text.includes('paid') && page1Text.includes('manual_credit') && page1Text.includes('referral_reward'), 'U24 distinguishes paid/manual_credit/referral_reward');

    // Next page -> page 2 contains task_capture & demo_grant
    await page.click('#r124-history-next');
    await page.waitForFunction(() => document.querySelector('#r124-history-list').textContent.includes('task_capture'));
    const page2Text = await page.textContent('#r124-history-list');
    assert(page2Text.includes('task_capture') && page2Text.includes('demo_grant'), 'U24 page 2 distinguishes task_capture and demo_grant');

    // Filter by mode=live, then open U25 from page 2 to verify preserved filter & cursor on Back
    await page.selectOption('#r124-history-mode', 'live');
    await page.waitForFunction(() => document.querySelectorAll('#r124-history-list li').length === 3);
    await page.click('#r124-history-next');
    await page.waitForFunction(() => document.querySelectorAll('#r124-history-list li').length === 1);
    await assertNoOverflow(page, 'history');

    // U25: Open detail of task_capture item
    await page.click('#r124-history-list [data-ledger-id="00000000-0000-4000-8000-000000000104"]');
    await page.waitForSelector('#r124-history-detail .r124-kv-list');
    const detailText = await page.textContent('#r124-history-detail');
    assert(detailText.includes('00000000-0000-4000-8000-000000000104'), 'U25 ledger_id shown');
    assert(detailText.includes('Списание за генерацию'), 'U25 label shown');
    assert(detailText.includes('-30'), 'U25 signed_amount shown');
    assert(detailText.includes('darkflow_token'), 'U25 unit shown');
    assert(detailText.includes('task:job-104'), 'U25 source_ref shown');
    assert(!detailText.includes('999999') && !detailText.includes('888888') && !detailText.includes('invented-comp'), 'U25 never shows before/after/compensations');
    await assertNoOverflow(page, 'history-detail');

    // Back returns to U24 with preserved filter & cursor (mode=live, page 2 = 1 item)
    await page.click('#r124-history-detail-back');
    await page.waitForSelector('#history:not([hidden])');
    assert.equal(await page.inputValue('#r124-history-mode'), 'live', 'U25 Back preserves mode filter');
    assert.equal(await page.locator('#r124-history-list li').count(), 1, 'U25 Back preserves page 2 cursor');
    assert(!(await page.locator('#r124-history-prev').isHidden()), 'U25 Back preserves Prev button');

    // Empty state check on U24
    await page.selectOption('#r124-history-kind', 'demo_grant');
    await page.waitForFunction(() => document.querySelector('#r124-history-status').textContent === 'Операций пока нет.');

    // Back to account -> U26 Profile
    await page.evaluate(() => fixtureBack.callback());
    await page.waitForSelector('#account:not([hidden])');
    await page.click('#account [data-panel="profile"]');
    await page.waitForSelector('#r124-profile-telegram-id');
    assert.equal(await page.inputValue('#r124-profile-telegram-id'), '777000111');
    assert(await page.locator('#r124-profile-telegram-id').evaluate(el => el.readOnly), 'U26 Telegram ID is read-only');
    assert((await page.textContent('#r124-profile-name')).includes('Анна Пилотова'));
    assert((await page.textContent('#r124-profile-consent')).includes('Условия приняты'));

    // Also verify missing observed name displays "Имя не указано"
    state.profileWithoutName = true;
    await page.click('#reload-profile');
    await page.waitForFunction(() => document.querySelector('#r124-profile-name').textContent.includes('Имя не указано'));

    // Theme change via U26 & parity with #settings-theme
    await page.click('#r124-profile-theme-light');
    await page.waitForFunction(() => document.documentElement.dataset.theme === 'light');
    await page.evaluate(() => fixtureBack.callback());
    await page.click('#account [data-panel="settings"]');
    assert(await page.locator('#settings-theme input[value="light"]').isChecked(), '#settings-theme stays synced');
    await page.check('#settings-theme input[value="dark"]');
    await page.waitForFunction(() => document.documentElement.dataset.theme === 'dark');
    await assertNoOverflow(page, 'profile-and-settings');

    // U36 Information -> U37 Legal (terms & privacy) -> U38 Help
    await page.click('[data-panel="home"]');
    await page.click('.fb-bottom-nav [data-nav-panel="information"]');
    await page.waitForSelector('#r124-info-terms-btn');
    await assertNoOverflow(page, 'information');

    await page.click('#r124-info-terms-btn');
    await page.waitForFunction(() => document.querySelector('#r124-legal-doc').textContent.includes('terms-v2'));
    assert((await page.textContent('#r124-legal-doc')).includes('Актуальное пользовательское соглашение FLOW BRIDGE.'));
    await assertNoOverflow(page, 'legal-terms');
    await page.click('#r124-legal-back');
    await page.waitForSelector('#information:not([hidden])');

    await page.click('#r124-info-privacy-btn');
    await page.waitForFunction(() => document.querySelector('#r124-legal-doc').textContent.includes('priv-v2'));
    assert((await page.textContent('#r124-legal-doc')).includes('Политика обработки персональных данных FLOW BRIDGE.'));
    await page.click('#r124-legal-back');
    await page.waitForSelector('#information:not([hidden])');

    await page.click('#r124-info-help-btn');
    await page.waitForFunction(() => document.querySelector('#r124-help-section').textContent.includes('FUNCTIONAL_TEST'));
    assert((await page.textContent('#r124-help-section')).includes('Реальные платежи'));
    await assertNoOverflow(page, 'help');
    await page.click('#r124-help-support-btn');
    await page.waitForSelector('#support:not([hidden])');

    // U35 Unavailable card: safe code, retry-read, Back to home, zero confirm auto-retry
    await page.evaluate(() => {
      window.__r124RetryReads = 0;
      window.R124UserSections.showUnavailable({
        code: 'DISPATCH_UNCERTAIN',
        origin: 'studio',
        onRetryRead: () => { window.__r124RetryReads += 1; },
      });
    });
    await page.waitForSelector('#unavailable:not([hidden])');
    const unavailText = await page.textContent('#r124-unavailable-card');
    assert(unavailText.includes('DISPATCH_UNCERTAIN'), 'U35 shows error code');
    assert(unavailText.includes('автоматически не выполняется'), 'U35 explains no auto confirm retry');
    await page.click('#r124-unavailable-retry');
    assert.equal(await page.evaluate(() => window.__r124RetryReads), 1, 'U35 explicit read retry works');
    await assertNoOverflow(page, 'unavailable');
    await page.click('#r124-unavailable-home');
    await page.waitForSelector('#home:not([hidden])');

    assert.equal(state.apiCalls.some(c => c.path.startsWith('/api/v1/admin/')), false, 'zero admin API calls');
    assert.deepEqual(errors, [], 'zero console/page errors');
    await context.close();
  } finally {
    server.close();
  }
}

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROMIUM_PATH,
    args: ['--no-sandbox'],
  });
  try {
    await runWalletOutageCheck(browser);
    await runFullWalkthrough(browser);
    console.log('R124 synthetic AT-UI PASS: U01-U04, U20, U24-U26, U35-U38 (320/360/390/430/1280 responsive, BackButton, zero admin controls, zero console/page errors)');
  } finally {
    await browser.close();
  }
})().catch(err => {
  console.error(err);
  process.exit(1);
});
