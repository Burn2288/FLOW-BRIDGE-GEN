/* Synthetic UI/HTTP only for R1-15 (A57-A59). Every request is intercepted; no real backend or pricing math in JS. */
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');

(async () => {
  const tariffsSource = fs.readFileSync(path.join(__dirname, '..', 'r115-tariffs.js'), 'utf8');
  assert(!/\b(parseFloat|Number\s*\(|Math\.(ceil|floor|round))\b/.test(tariffsSource), 'r115-tariffs.js must not use JS Number/float pricing math');

  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROMIUM_PATH,
    args: ['--no-sandbox'],
  });

  try {
    const page = await browser.newPage();
    const pageErrors = [];
    const consoleErrors = [];
    const requests = [];
    page.on('pageerror', e => pageErrors.push(e.message));
    page.on('console', msg => {
      if (msg.type() === 'error' && !/Failed to load resource: the server responded with a status of (403|409|422|503)/.test(msg.text())) {
        consoleErrors.push(msg.text());
      }
    });

    const RAW_SECRET = 'RAW_R115_SECRET_MUST_NEVER_LEAK';
    let denied = false;
    let nextFail = null;

    const tariffs = new Map([
      ['bnd-flux-a', {
        binding: {
          binding_id: 'bnd-flux-a',
          provider: 'agg-a',
          model_id: 'flux-pro',
          display_name: 'Flux Pro',
          category: 'image',
        },
        revision: '1',
        state: 'published',
        price_available: true,
        retail_units: 11,
        retail_unit: 'darkflow_token',
        published: {
          id: 'pol-flux-v1',
          revision: '1',
          state: 'published',
          source_cost: '0.125',
          source_currency: 'USD',
          source_unit: 'request',
          basis: 'request',
          conversion_num: '80',
          conversion_den: '1',
          conversion_revision: 'fx-2026-12-05',
          fx_source: 'cbr-manual',
          fx_expires_at: '2026-12-06T00:00:00Z',
          cost_observed_at: '2026-12-05T18:00:00Z',
          cost_valid_until: '2026-12-06T00:00:00Z',
          markup_kind: 'percent',
          markup_bps: 500,
          markup_fixed: null,
          retail_units: 11,
          retail_unit: 'darkflow_token',
          free_route_approved: false,
          created_at: '2026-12-05T18:00:00Z',
          reason: 'Initial FE01 tariff',
          secret_value: RAW_SECRET,
        },
        draft: null,
        draft_version: null,
        versions: [
          {
            id: 'pol-flux-v1',
            revision: '1',
            state: 'published',
            source_cost: '0.125',
            source_currency: 'USD',
            source_unit: 'request',
            basis: 'request',
            conversion_num: '80',
            conversion_den: '1',
            conversion_revision: 'fx-2026-12-05',
            fx_source: 'cbr-manual',
            markup_kind: 'percent',
            markup_bps: 500,
            markup_fixed: null,
            retail_units: 11,
            retail_unit: 'darkflow_token',
            created_at: '2026-12-05T18:00:00Z',
            reason: 'Initial FE01 tariff',
            rollback_of: null,
          },
        ],
        audit: [
          { action: 'tariff.publish', reason: 'Initial FE01 tariff', created_at: '2026-12-05T18:00:00Z' },
        ],
      }],
      ['bnd-unknown', {
        binding: {
          binding_id: 'bnd-unknown',
          provider: 'agg-b',
          model_id: 'mystery-v1',
          display_name: 'Mystery Model',
          category: 'video',
        },
        revision: '1',
        state: 'published',
        price_available: false,
        retail_units: null,
        retail_unit: 'darkflow_token',
        unknown_price_text: 'Цена недоступна. Запуск закрыт.',
        published: {
          id: 'pol-unk-v1',
          revision: '1',
          state: 'published',
          source_cost: null,
          source_currency: 'USD',
          source_unit: 'second',
          basis: 'second',
          conversion_num: '80',
          conversion_den: '1',
          conversion_revision: 'fx-missing',
          fx_source: '',
          fx_expires_at: null,
          cost_observed_at: null,
          cost_valid_until: null,
          markup_kind: 'fixed',
          markup_bps: null,
          markup_fixed: 2,
          retail_units: null,
          retail_unit: 'darkflow_token',
          free_route_approved: false,
          created_at: '2026-12-05T17:00:00Z',
          reason: 'Unknown cost seed',
        },
        draft: null,
        draft_version: null,
        versions: [],
        audit: [],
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
          body: "window.Telegram={WebApp:{initData:'synthetic-r115',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}",
        });
      }

      if (p.startsWith('/api/')) {
        requests.push({ method, path: p, headers: req.headers() });
        assert(!p.includes('/jobs') && !p.includes('/generate') && !p.includes('/quotes'), 'no execution/quote mutation from admin tariffs UI: ' + p);

        if (p === '/api/v1/session') {
          return route.fulfill({ json: { data: { token: 'fixture-admin', scope: 'admin', user_id: 'admin-1' } } });
        }
        if (denied) {
          return route.fulfill({ status: 403, json: { error: { code: 'ADMIN_REQUIRED' } } });
        }
        if (nextFail) {
          const fail = nextFail;
          nextFail = null;
          return route.fulfill({ status: fail.status, json: { error: { code: fail.code } } });
        }

        if (p === '/api/v1/admin/tariffs' && method === 'GET') {
          const items = [...tariffs.values()].map(t => ({
            binding_id: t.binding.binding_id,
            provider: t.binding.provider,
            model_id: t.binding.model_id,
            display_name: t.binding.display_name,
            category: t.binding.category,
            revision: t.revision,
            state: t.state,
            price_available: t.price_available,
            retail_units: t.retail_units,
            retail_unit: t.retail_unit,
            published: t.published,
          }));
          return route.fulfill({ json: { data: { items, next_cursor: null } } });
        }

        const m = p.match(/^\/api\/v1\/admin\/tariffs\/([^/]+)(?:\/(draft|preview|publish|rollback|versions))?$/);
        if (m) {
          const bindingId = decodeURIComponent(m[1]);
          const action = m[2] || '';
          const t = tariffs.get(bindingId);
          assert(t, 'known tariff binding: ' + bindingId);

          if (!action && method === 'GET') {
            return route.fulfill({ json: { data: t } });
          }
          if (action === 'versions' && method === 'GET') {
            return route.fulfill({ json: { data: { items: t.versions, audit: t.audit, next_cursor: null } } });
          }
          if (action === 'draft' && method === 'POST') {
            assert(req.headers()['idempotency-key'], 'draft requires Idempotency-Key');
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, t.revision);
            assert.equal(typeof body.source_cost === 'string' || body.source_cost === null, true);
            const draftId = 'pol-draft-' + crypto.randomUUID().slice(0, 8);
            t.draft_version = draftId;
            t.draft = { id: draftId, ...body, state: 'draft' };
            return route.fulfill({ json: { data: { revision: t.revision, draft_version: draftId, draft: t.draft } } });
          }
          if (action === 'preview' && method === 'POST') {
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, t.revision);
            const serverRetail = t.draft?.markup_kind === 'fixed' ? 15 : 12;
            return route.fulfill({
              json: {
                data: {
                  preview_id: 'prev-' + crypto.randomUUID().slice(0, 8),
                  fingerprint: 'f'.repeat(64),
                  revision: t.revision,
                  price_available: true,
                  retail_units: serverRetail,
                  retail_unit: 'darkflow_token',
                  diff: {
                    previous_retail: t.retail_units,
                    next_retail: serverRetail,
                    markup_kind: t.draft?.markup_kind,
                    markup_fixed: t.draft?.markup_fixed,
                    secret_value: RAW_SECRET,
                  },
                },
              },
            });
          }
          if (action === 'publish' && method === 'POST') {
            assert(req.headers()['idempotency-key'], 'publish requires Idempotency-Key');
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, t.revision);
            const nextRev = String(Number(t.revision) + 1);
            const newId = 'pol-flux-v' + nextRev;
            const retailUnits = t.draft.markup_kind === 'fixed' ? 15 : 12;
            const published = {
              ...t.draft,
              id: newId,
              revision: nextRev,
              state: 'published',
              retail_units: retailUnits,
              retail_unit: 'darkflow_token',
              created_at: '2026-12-05T18:10:00Z',
              reason: body.reason,
              rollback_of: null,
            };
            t.versions[0].state = 'superseded';
            t.versions.unshift(published);
            t.published = published;
            t.draft = null;
            t.draft_version = null;
            t.revision = nextRev;
            t.retail_units = retailUnits;
            t.audit.unshift({ action: 'tariff.publish', reason: body.reason, created_at: '2026-12-05T18:10:00Z' });
            return route.fulfill({ json: { data: { revision: nextRev, published_version: newId, published } } });
          }
          if (action === 'rollback' && method === 'POST') {
            assert(req.headers()['idempotency-key'], 'rollback requires Idempotency-Key');
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, t.revision);
            const src = t.versions.find(v => v.id === body.source_version);
            assert(src, 'rollback source version exists');
            const nextRev = String(Number(t.revision) + 1);
            const newId = 'pol-flux-v' + nextRev;
            const published = {
              ...src,
              id: newId,
              revision: nextRev,
              state: 'published',
              created_at: '2026-12-05T18:20:00Z',
              reason: body.reason,
              rollback_of: src.id,
            };
            t.versions[0].state = 'superseded';
            t.versions.unshift(published);
            t.published = published;
            t.revision = nextRev;
            t.retail_units = published.retail_units;
            t.audit.unshift({ action: 'tariff.rollback', reason: body.reason, created_at: '2026-12-05T18:20:00Z' });
            return route.fulfill({ json: { data: { revision: nextRev, published_version: newId, published } } });
          }
        }
        return route.fulfill({ status: 404, json: { error: { code: 'NOT_FOUND' } } });
      }

      const file = p === '/' ? 'admin.html' : p.replace('/assets/', '');
      if (!['admin.html', 'admin.js', 'r114-routing.js', 'r115-tariffs.js', 'r119-gateways.js', 'r122-support-admin.js', 'r118-referrals-admin.js', 'r120-manual-credit.js', 'r123-notifications.js', 'style.css', 'shell.js', 'legal-view.js'].includes(file)) {
        return route.abort();
      }
      let body = fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
      if (file === 'admin.html' && !body.includes('id="admin-tariffs"')) {
        body = body
          .replace('<script src="/assets/r114-routing.js" defer></script>', '<script src="/assets/r114-routing.js" defer></script><script src="/assets/r115-tariffs.js" defer></script>')
          .replace('<button type="button" data-route="routes">Маршруты категорий →</button>', '<button type="button" data-route="routes">Маршруты категорий →</button><button type="button" data-route="tariffs">Тарифы и наценки →</button>')
          .replace('<section id="admin-access" hidden>', '<section id="admin-tariffs" hidden></section><section id="admin-access" hidden>');
      }
      if (file === 'admin.js' && !body.includes("'tariffs'")) {
        body = body
          .replace("routes:'provider-settings',", "routes:'provider-settings',tariffs:'provider-settings',")
          .replace("window.__r114Routing?.reset?.();", "window.__r114Routing?.reset?.();window.R115Tariffs?.reset?.();")
          .replace("'routes']", "'routes','tariffs']")
          .replace("'routes'])", "'routes','tariffs'])")
          .replace("if (['studios','models','routes'].includes(target)) window.__r114Routing?.load?.(target);", "if (['studios','models','routes'].includes(target)) window.__r114Routing?.load?.(target);if (target === 'tariffs') window.R115Tariffs?.load?.();");
      }
      return route.fulfill({
        contentType: file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html',
        body,
      });
    });

    await page.goto('https://admin.flowgen.jcmir.ru/');
    await page.waitForFunction(() => document.querySelector('#admin-session-status').textContent.includes('Подключено'));

    await page.click('[data-route=provider-settings]');
    await page.click('[data-route=tariffs]');
    await page.waitForFunction(() => document.querySelector('#tariffs-status').textContent.includes('Тарифы загружены'));

    // A57: List renders known tariff and unknown-cost tariff without fake 0
    const fluxCard = page.locator('#tariffs-list article[data-binding-id="bnd-flux-a"]');
    const fluxText = await fluxCard.textContent();
    assert(fluxText.includes('Flux Pro') && fluxText.includes('agg-a') && fluxText.includes('bnd-flux-a'));
    assert(fluxText.includes('0.125 USD request') && fluxText.includes('cbr-manual') && fluxText.includes('11 darkflow_token'));

    const unkCard = page.locator('#tariffs-list article[data-binding-id="bnd-unknown"]');
    const unkText = await unkCard.textContent();
    assert(unkText.includes('Цена недоступна. Запуск закрыт.'));
    assert(!/\b0 darkflow_token\b/.test(unkText), 'unknown cost must never render 0 darkflow_token');

    // A58: Open editor, switch to fixed markup, test 409 error state preservation, then save/preview/publish
    await fluxCard.getByRole('button', { name: 'Настроить тариф' }).click();
    await page.waitForSelector('#tariff-editor:not([hidden])');
    assert((await page.textContent('#tariff-meta')).includes('11 darkflow_token'));

    await page.selectOption('#tariff-markup-kind', 'fixed');
    await page.fill('#tariff-markup-fixed', '5');
    await page.fill('#tariff-reason', 'Fixed markup v2');

    nextFail = { status: 409, code: 'REVISION_CONFLICT' };
    await page.click('#tariff-save-draft');
    await page.waitForFunction(() => document.querySelector('#tariffs-status').textContent.includes('REVISION_CONFLICT'));
    assert.equal(await page.inputValue('#tariff-markup-fixed'), '5', '409 preserves form input');

    nextFail = { status: 422, code: 'VALIDATION_ERROR' };
    await page.click('#tariff-save-draft');
    await page.waitForFunction(() => document.querySelector('#tariffs-status').textContent.includes('VALIDATION_ERROR'));
    assert.equal(await page.inputValue('#tariff-reason'), 'Fixed markup v2', '422 preserves reason input');

    await page.click('#tariff-save-draft');
    await page.waitForFunction(() => document.querySelector('#tariffs-status').textContent.includes('Черновик сохранён'));
    await page.click('#tariff-preview-btn');
    await page.waitForSelector('#tariff-preview-box:not([hidden])');
    const previewText = await page.textContent('#tariff-preview-details');
    assert(previewText.includes('15 darkflow_token'), 'server-computed retail shown in preview');
    assert(!(await page.content()).includes(RAW_SECRET), 'secret redacted from preview DOM');

    assert(await page.locator('#tariff-publish-btn').isDisabled(), 'publish disabled until confirmed');
    await page.check('#tariff-publish-confirm');
    assert(!(await page.locator('#tariff-publish-btn').isDisabled()), 'publish enabled after check');
    await page.click('#tariff-publish-btn');
    await page.waitForFunction(() => document.querySelector('#tariffs-status').textContent.includes('Тариф опубликован новой версией'));
    assert((await page.textContent('#tariff-meta')).includes('15 darkflow_token'));
    assert((await fluxCard.textContent()).includes('15 darkflow_token'));

    // A59: Version history & rollback to v1 creating prospective revision 3
    const historyText = await page.textContent('#tariff-history');
    assert(historyText.includes('Версия 2') && historyText.includes('Версия 1') && historyText.includes('tariff.publish'));
    await page.getByRole('button', { name: 'Подтвердить откат' }).isHidden();
    await page.getByRole('button', { name: 'Подготовить откат к версии 1' }).click();
    await page.waitForSelector('#tariff-rollback-panel:not([hidden])');
    assert(await page.locator('#tariff-rollback-submit').isDisabled(), 'rollback requires confirm checkbox');
    await page.fill('#tariff-rollback-reason', 'Rollback to FE01 tariff');
    await page.check('#tariff-rollback-confirm');
    await page.click('#tariff-rollback-submit');
    await page.waitForFunction(() => document.querySelector('#tariffs-status').textContent.includes('Откат тарифа опубликован новой версией'));
    assert((await page.textContent('#tariff-meta')).includes('ревизия: 3') && (await page.textContent('#tariff-meta')).includes('11 darkflow_token'));
    assert((await page.textContent('#tariff-history')).includes('Откат от версии: pol-flux-v1'));

    // Responsive 320 / 390 / 1280 with zero horizontal scroll
    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal overflow at ' + width);
    }

    // Cancel closes editor cleanly
    await page.click('#tariff-cancel-btn');
    assert(await page.locator('#tariff-editor').isHidden(), 'cancel hides editor');

    // 403 revocation cleanup
    denied = true;
    await page.click('#tariffs-reload');
    await page.waitForFunction(() => document.querySelector('#admin-session-status').textContent.includes('отозван'));
    assert.equal(await page.textContent('#tariffs-list'), '');
    assert.deepEqual(pageErrors, []);
    assert.deepEqual(consoleErrors, []);

    console.log('R115 synthetic UI PASS: A57 list & unknown price guard, A58 fixed/percent draft/preview/CAS publish/409/422, A59 history & rollback rev 3, 320/390/1280 responsive, 403 cleanup, zero JS Number pricing math');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exit(1);
});
