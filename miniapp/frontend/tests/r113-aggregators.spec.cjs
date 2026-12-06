/* Synthetic UI/HTTP only. Every request is intercepted; no provider traffic or native proof. */
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROMIUM_PATH,
    args: ['--no-sandbox'],
  });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));

    const RAW_SECRET = 'RAW_PROVIDER_SECRET_SHOULD_NEVER_APPEAR_IN_DOM';
    let denied = false;
    let nextFail = null;
    let catalogRefreshCount = 0;

    function template(kind) {
      return {
        base_url: 'https://' + kind + '.example.invalid',
        secret_ref: 'CLODEX_API_KEY',
        auth: {scheme: 'bearer'},
        operations: {
          generate: {method: 'POST', path: '/generate', fields: {prompt: {input: 'prompt'}}, response: {id: ['id'], output: ['result']}},
          catalog: {method: 'GET', path: '/models', response: {items: ['items'], item_id: ['id'], item_name: ['name']}},
          balance: {method: 'GET', path: '/balance', response: {amount: ['available'], currency: ['currency'], unit: ['unit']}},
        },
        limits: {timeout_seconds: 30, max_response_bytes: 2097152},
      };
    }

    const templates = {
      sync_json: template('sync_json'),
      async_json: template('async_json'),
      multipart: template('multipart'),
    };

    const stableModelId = '11111111-1111-4111-8111-111111111111';
    const providers = new Map();

    const makeVersion = (key, rev, title, secretRef, state = 'published') => ({
      id: '00000000-0000-4000-8000-00000000000' + rev,
      provider_key: key,
      revision: String(rev),
      title,
      template_kind: 'sync_json',
      config: {
        ...templates.sync_json,
        secret_ref: secretRef,
      },
      content_hash: 'a'.repeat(64),
      actor_id: '00000000-0000-4000-8000-000000000100',
      reason: 'Synthetic seed v' + rev,
      rollback_of: null,
      created_at: '2026-12-05T09:00:00Z',
      state,
    });

    const vA = makeVersion('agg-a', 1, 'Общий агрегатор', 'CLODEX_API_KEY');
    const vB = makeVersion('agg-b', 1, 'Общий агрегатор', 'ANYMODEL_API_KEY');

    providers.set('agg-a', {
      dto: {
        provider_key: 'agg-a',
        binding_id: 'agg-a',
        id: 'agg-a',
        title: 'Общий агрегатор',
        display_name: 'Общий агрегатор',
        revision: '1',
        state: 'published',
        archived: false,
        enabled: true,
        catalog_revision: '1',
        created_at: '2026-12-05T09:00:00Z',
        updated_at: '2026-12-05T10:00:00Z',
        draft_version: null,
        published_version: vA.id,
        draft: null,
        published: vA,
        secret: {ref: 'CLODEX_API_KEY', configured: true, masked: '[server-side]', available: true, _private: RAW_SECRET},
      },
      catalog: {
        state: 'known',
        catalog_revision: '1',
        observed_at: '2026-12-05T10:00:00Z',
        auto_approved: false,
        models: [
          {
            stable_model_id: stableModelId,
            external_model_id: 'flux-pro',
            display_name: 'Flux Pro v1',
            first_seen_revision: 1,
            last_seen_revision: 1,
            present_in_latest: true,
            approved: false,
          },
        ],
      },
      balance: {
        state: 'known',
        amount: '0.00',
        currency: 'USD',
        unit: 'credits',
        observed_at: '2026-12-05T10:00:00Z',
        last_known: null,
      },
      versions: [vA],
      audit: [
        {revision: '1', action: 'provider.publish', reason: 'Synthetic seed v1', actor_id: '100', created_at: '2026-12-05T10:00:00Z'},
      ],
    });

    providers.set('agg-b', {
      dto: {
        provider_key: 'agg-b',
        binding_id: 'agg-b',
        id: 'agg-b',
        title: 'Общий агрегатор',
        display_name: 'Общий агрегатор',
        revision: '2',
        state: 'published',
        archived: false,
        enabled: true,
        catalog_revision: '3',
        created_at: '2026-12-05T09:10:00Z',
        updated_at: '2026-12-05T10:05:00Z',
        draft_version: null,
        published_version: vB.id,
        draft: null,
        published: vB,
        secret: {ref: 'ANYMODEL_API_KEY', configured: true, masked: '[server-side]', available: false},
      },
      catalog: {
        state: 'unavailable',
        catalog_revision: '3',
        observed_at: '2026-12-05T09:30:00Z',
        error_code: 'UPSTREAM_TIMEOUT',
        auto_approved: false,
        models: [],
        last_known: {
          catalog_revision: '3',
          observed_at: '2026-12-05T09:15:00Z',
          models: [
            {
              stable_model_id: '22222222-2222-4222-8222-222222222222',
              external_model_id: 'flux-pro',
              display_name: 'Cached Model',
              present_in_latest: true,
            },
          ],
        },
      },
      balance: {
        state: 'stale',
        amount: '42.50',
        currency: 'USD',
        unit: 'USD',
        observed_at: '2026-12-05T09:50:00Z',
        last_known: null,
      },
      versions: [vB],
      audit: [
        {revision: '2', action: 'provider.publish', reason: 'Synthetic seed v2', actor_id: '100', created_at: '2026-12-05T10:05:00Z'},
      ],
    });

    providers.set('agg-c', {
      dto: {
        provider_key: 'agg-c',
        binding_id: 'agg-c',
        id: 'agg-c',
        title: 'Неподдерживаемый баланс',
        display_name: 'Неподдерживаемый баланс',
        revision: '1',
        state: 'disabled',
        archived: false,
        enabled: false,
        catalog_revision: '0',
        created_at: '2026-12-05T08:00:00Z',
        updated_at: '2026-12-05T08:30:00Z',
        draft_version: null,
        published_version: makeVersion('agg-c', 1, 'Неподдерживаемый баланс', null, 'disabled').id,
        draft: null,
        published: makeVersion('agg-c', 1, 'Неподдерживаемый баланс', null, 'disabled'),
        secret: {ref: null, configured: false, masked: null, available: null},
      },
      catalog: {
        state: 'unsupported',
        catalog_revision: '0',
        observed_at: null,
        models: [],
      },
      balance: {
        state: 'unsupported',
        amount: null,
        currency: null,
        unit: null,
        observed_at: null,
      },
      versions: [makeVersion('agg-c', 1, 'Неподдерживаемый баланс', null, 'disabled')],
      audit: [],
    });

    providers.set('agg-d', {
      dto: {
        provider_key: 'agg-d',
        binding_id: 'agg-d',
        id: 'agg-d',
        title: 'Недоступный баланс',
        display_name: 'Недоступный баланс',
        revision: '1',
        state: 'published',
        archived: false,
        enabled: true,
        catalog_revision: '1',
        created_at: '2026-12-05T08:10:00Z',
        updated_at: '2026-12-05T08:40:00Z',
        draft_version: null,
        published_version: makeVersion('agg-d', 1, 'Недоступный баланс', 'FAL_KEY').id,
        draft: null,
        published: makeVersion('agg-d', 1, 'Недоступный баланс', 'FAL_KEY'),
        secret: {ref: 'FAL_KEY', configured: true, masked: '[server-side]', available: true},
      },
      catalog: {
        state: 'stale',
        catalog_revision: '1',
        observed_at: '2026-12-05T08:20:00Z',
        models: [
          {
            stable_model_id: '33333333-3333-4333-8333-333333333333',
            external_model_id: 'sdxl',
            display_name: 'SDXL',
          },
        ],
      },
      balance: {
        state: 'unavailable',
        amount: null,
        currency: null,
        unit: null,
        error_code: 'UPSTREAM_503',
        observed_at: '2026-12-05T08:40:00Z',
        last_known: {
          amount: '19.75',
          currency: 'USD',
          unit: 'credits',
          observed_at: '2026-12-05T08:05:00Z',
        },
      },
      versions: [makeVersion('agg-d', 1, 'Недоступный баланс', 'FAL_KEY')],
      audit: [],
    });

    function safeDto(dto) {
      const copy = JSON.parse(JSON.stringify(dto));
      if (copy.secret) delete copy.secret._private;
      return copy;
    }

    await page.route('**/*', async route => {
      const req = route.request();
      const u = new URL(req.url());
      const p = u.pathname;
      if (u.hostname === 'telegram.org') {
        return route.fulfill({
          contentType: 'text/javascript',
          body: "window.Telegram={WebApp:{initData:'synthetic',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}",
        });
      }
      if (p.startsWith('/api/')) {
        if (p === '/api/v1/session') {
          return route.fulfill({json: {data: {token: 'fixture', scope: 'admin', user_id: 'fixture'}}});
        }
        if (denied) {
          return route.fulfill({status: 403, json: {error: {code: 'ADMIN_REQUIRED'}}});
        }
        if (nextFail) {
          const fail = nextFail;
          nextFail = null;
          return route.fulfill({status: fail.status, json: {error: {code: fail.code}}});
        }
        const root = '/api/v1/admin/providers';
        if (p === root && req.method() === 'GET') {
          const items = [...providers.values()].map(entry => ({
            ...safeDto(entry.dto),
            balance: entry.balance,
            catalog: entry.catalog,
          }));
          return route.fulfill({json: {data: {items, next_cursor: null, templates}}});
        }
        const key = decodeURIComponent(p.split('/')[5] || '');
        const entry = providers.get(key);
        assert(entry, 'known provider: ' + key);
        if (p.endsWith('/versions')) {
          return route.fulfill({json: {data: {items: entry.versions, audit: entry.audit, next_cursor: null}}});
        }
        if (p.endsWith('/status')) {
          return route.fulfill({json: {data: {provider: safeDto(entry.dto), catalog: entry.catalog, balance: entry.balance}}});
        }
        if (p.endsWith('/catalogue/refresh')) {
          catalogRefreshCount++;
          entry.dto.catalog_revision = '2';
          entry.dto.updated_at = '2026-12-05T10:15:00Z';
          entry.catalog = {
            state: 'known',
            catalog_revision: '2',
            observed_at: '2026-12-05T10:15:00Z',
            auto_approved: false,
            models: [
              {
                stable_model_id: stableModelId,
                external_model_id: 'flux-pro',
                display_name: 'Flux Pro v2',
                first_seen_revision: 1,
                last_seen_revision: 2,
                present_in_latest: true,
                approved: false,
              },
            ],
          };
          return route.fulfill({status: 202, json: {data: entry.catalog}});
        }
        if (p.endsWith('/balance/refresh')) {
          return route.fulfill({status: 202, json: {data: entry.balance}});
        }
        if (p.endsWith('/archive')) {
          const body = req.postDataJSON();
          assert.equal(body.expected_revision, entry.dto.revision);
          assert(body.reason && body.reason.trim().length > 0);
          entry.dto.revision = String(Number(entry.dto.revision) + 1);
          entry.dto.state = 'archived';
          entry.dto.archived = true;
          entry.dto.enabled = false;
          entry.dto.updated_at = '2026-12-05T10:20:00Z';
          entry.audit.unshift({
            revision: entry.dto.revision,
            action: 'provider.archive',
            reason: body.reason,
            actor_id: '100',
            created_at: '2026-12-05T10:20:00Z',
          });
          return route.fulfill({json: {data: safeDto(entry.dto)}});
        }
        return route.fulfill({json: {data: safeDto(entry.dto)}});
      }
      const file = p === '/' ? 'admin.html' : p.replace('/assets/', '');
      if (!['admin.html', 'admin.js', 'r114-routing.js', 'r115-tariffs.js', 'r119-gateways.js', 'r122-support-admin.js', 'r118-referrals-admin.js', 'style.css', 'shell.js', 'legal-view.js'].includes(file)) {
        return route.abort();
      }
      return route.fulfill({
        contentType: file.endsWith('.js') ? 'text/javascript' : file.endsWith('.css') ? 'text/css' : 'text/html',
        body: fs.readFileSync(path.join(__dirname, '..', file)),
      });
    });

    await page.goto('https://admin.flowgen.jcmir.ru/');
    await page.waitForFunction(() => document.querySelector('#admin-session-status').textContent.includes('Подключено'));
    await page.click('[data-route=provider-settings]');
    await page.click('[data-route=providers]');
    await page.waitForFunction(() => document.querySelector('#provider-status').textContent.includes('Данные загружены'));

    // 1. Two providers with identical display_name, distinct binding_id, and real timestamps in list
    const listButtons = await page.locator('#provider-list button').allTextContents();
    assert.equal(listButtons.length, 4);
    assert(listButtons[0].includes('Общий агрегатор') && listButtons[0].includes('ID agg-a') && listButtons[0].includes('0.00 credits') && listButtons[0].includes('кат. рев. 1') && listButtons[0].includes('2026-12-05T10:00:00Z'));
    assert(listButtons[1].includes('Общий агрегатор') && listButtons[1].includes('ID agg-b') && listButtons[1].includes('42.50 USD (устарел)') && listButtons[1].includes('кат. рев. 3') && listButtons[1].includes('2026-12-05T09:50:00Z'));
    assert(listButtons[2].includes('баланс: не поддерживается (н/д)'));
    assert(listButtons[3].includes('баланс: н/д'));

    // 2. Check all 4 balance states & masked secrets on detail cards
    // 2a. agg-c (unsupported)
    await page.locator('#provider-list button').nth(2).click();
    await page.waitForFunction(() => document.querySelector('#provider-detail').textContent.includes('ID agg-c'));
    const detailC = await page.textContent('#provider-detail');
    assert(detailC.includes('Не поддерживается · н/д'));
    assert(detailC.includes('не поддерживается · н/д'));
    assert(!/Не поддерживается · 0\b/.test(detailC), 'unsupported must not render 0');

    // 2b. agg-d (unavailable with last_known + stale catalog)
    await page.locator('#provider-list button').nth(3).click();
    await page.waitForFunction(() => document.querySelector('#provider-detail').textContent.includes('ID agg-d'));
    const detailD = await page.textContent('#provider-detail');
    assert(detailD.includes('Недоступен · н/д · UPSTREAM_503'));
    assert(detailD.includes('Последнее известное значение: 19.75 credits (2026-12-05T08:05:00Z)'));
    assert(detailD.includes('устарел · 2026-12-05T08:20:00Z'));
    assert(!/Недоступен · 0\b/.test(detailD), 'unavailable must not render null as 0');

    // 2c. agg-b (stale balance + unavailable catalog with last_known + missing server secret)
    await page.locator('#provider-list button').nth(1).click();
    await page.waitForFunction(() => document.querySelector('#provider-detail').textContent.includes('ID agg-b'));
    const detailB = await page.textContent('#provider-detail');
    assert(detailB.includes('Общий агрегатор'));
    assert(detailB.includes('ID agg-b'));
    assert(detailB.includes('ANYMODEL_API_KEY · Не задан на сервере (значение скрыто)'));
    assert(detailB.includes('42.50 USD · устарел · 2026-12-05T09:50:00Z'));
    assert(detailB.includes('Последний известный каталог (рев. 3) · 2026-12-05T09:15:00Z:'));
    assert(detailB.includes('Cached Model · flux-pro · stable: 22222222-2222-4222-8222-222222222222'));

    // 2d. agg-a (known genuine 0.00 credits + available server secret + catalog rev 1)
    await page.locator('#provider-list button').nth(0).click();
    await page.waitForFunction(() => document.querySelector('#provider-detail').textContent.includes('ID agg-a'));
    const detailA = await page.textContent('#provider-detail');
    assert(detailA.includes('Общий агрегатор'));
    assert(detailA.includes('ID agg-a'));
    assert(detailA.includes('Создано: 2026-12-05T09:00:00Z · Обновлено: 2026-12-05T10:00:00Z'));
    assert(detailA.includes('CLODEX_API_KEY · Доступен на сервере (значение скрыто)'));
    assert(detailA.includes('0.00 credits · актуален · 2026-12-05T10:00:00Z'));
    assert(detailA.includes('Ревизия каталога: 1'));
    assert(detailA.includes('Flux Pro v1 · flux-pro · stable: ' + stableModelId));
    assert(detailA.includes('Обновление каталога не утверждает модели и цены автоматически'));
    assert(!(await page.content()).includes(RAW_SECRET), 'raw secret must never appear in DOM');

    // 3. Catalogue refresh updating catalog_revision (1 -> 2) while keeping identical stable_model_id
    await page.getByRole('button', {name: 'Обновить каталог', exact: true}).click();
    await page.waitForFunction(() => document.querySelector('#provider-detail').textContent.includes('Ревизия каталога: 2'));
    assert.equal(catalogRefreshCount, 1);
    const detailAfterRefresh = await page.textContent('#provider-detail');
    assert(detailAfterRefresh.includes('Flux Pro v2 · flux-pro · stable: ' + stableModelId));

    // 4. Safe error display on HTTP 503 and 409 without breaking card
    nextFail = {status: 503, code: 'EGRESS_TIMEOUT'};
    await page.getByRole('button', {name: 'Обновить баланс', exact: true}).click();
    await page.waitForFunction(() => document.querySelector('#provider-status').textContent.includes('EGRESS_TIMEOUT'));
    assert((await page.textContent('#provider-detail')).includes('ID agg-a'), '503 keeps card intact');

    nextFail = {status: 409, code: 'STALE_REVISION'};
    await page.fill('#provider-reason', 'Trigger conflict test');
    await page.getByRole('button', {name: 'Отключить подключение', exact: true}).click();
    await page.waitForFunction(() => document.querySelector('#provider-status').textContent.includes('STALE_REVISION'));
    assert((await page.textContent('#provider-detail')).includes('ID agg-a'), '409 keeps card intact');

    // 5. Explicit Archive flow (A46): checkbox gate, transition to archived, read-only history & observations preserved
    await page.getByRole('button', {name: 'Архивировать подключение', exact: true}).click();
    await page.waitForSelector('#provider-archive-confirm:not([hidden])');
    assert(await page.locator('#provider-archive-submit').isDisabled(), 'archive submit disabled until checkbox checked');
    assert((await page.textContent('#provider-archive-confirm')).includes('Подтверждаю архивирование: новые задания будут заблокированы, исторические работы и версии сохранятся'));
    await page.check('#provider-archive-approve');
    assert(!(await page.locator('#provider-archive-submit').isDisabled()), 'archive submit enabled after check');
    await page.fill('#provider-reason', 'Archive agg-a binding');
    await page.click('#provider-archive-submit');
    await page.waitForFunction(() => document.querySelector('#provider-detail').textContent.includes('Подключение в архиве: новые задания запрещены, история и прошлые работы сохранены.'));

    assert(await page.locator('#provider-form').isHidden(), 'editor form hidden when archived');
    for (const label of ['Отключить подключение', 'Включить подключение', 'Обновить каталог', 'Обновить баланс', 'Архивировать подключение']) {
      assert.equal(await page.getByRole('button', {name: label, exact: true}).count(), 0, 'mutation/refresh button hidden: ' + label);
    }
    assert.equal(await page.locator('#provider-history button').count(), 0, 'rollback buttons hidden when archived');
    const archivedDetail = await page.textContent('#provider-detail');
    assert(archivedDetail.includes('archived'));
    assert(archivedDetail.includes('Ревизия каталога: 2'));
    assert(archivedDetail.includes('stable: ' + stableModelId));
    assert(archivedDetail.includes('0.00 credits · актуален'));
    const archivedHistory = await page.textContent('#provider-history');
    assert(archivedHistory.includes('Версия 1') && archivedHistory.includes('provider.archive'));
    assert((await page.locator('#provider-list button').nth(0).textContent()).includes('В архиве'));

    // 6. Responsive 320 / 390 / 1280 with zero horizontal overflow
    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({width, height: 900});
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no horizontal scroll at ' + width);
    }

    // 7. 403 denial cleanup
    denied = true;
    await page.click('#provider-reload');
    await page.waitForFunction(() => document.querySelector('#admin-session-status').textContent.includes('отозван'));
    assert.equal(await page.textContent('#provider-detail'), '');
    assert.equal(await page.textContent('#provider-list'), '');
    assert.equal(await page.textContent('#provider-history'), '');
    assert.equal(await page.inputValue('#provider-operations'), '');
    assert.deepEqual(errors, []);

    console.log('R113 synthetic UI PASS: duplicate display_name + distinct binding_id, 4 balance states (0.00/stale/unsupported/unavailable+last_known), catalog rev 1->2 stable_model_id, archive checkbox/read-only preservation, masked secrets, 409/503 safe errors, 320/390/1280, 403 cleanup');
  } finally {
    await browser.close();
  }
})().catch(e => {
  console.error(e);
  process.exit(1);
});
