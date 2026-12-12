/* Synthetic UI/HTTP only for R1-14 (A48-A56). Every request is intercepted; no real backend or generation traffic. */
const { chromium } = require('playwright');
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
    const requests = [];
    page.on('pageerror', e => errors.push(e.message));

    const RAW_SECRET = 'RAW_R114_SECRET_MUST_NEVER_LEAK';
    let denied = false;
    let nextFail = null;

    const routeStore = new Map([
      ['image', {
        category: 'image',
        revision: '1',
        enabled: true,
        selection_policy: 'deterministic_priority',
        allow_paid_fallback_after_unknown: false,
        published_id: 'rt-img-v1',
        draft_id: null,
        draft: null,
        updated_at: '2026-12-05T10:00:00Z',
        bindings: [
          { binding_id: 'bnd-flux-a', provider: 'agg-a', model_id: 'flux-pro', display_name: 'Flux Pro', priority: 1, enabled: true, compatible: true },
          { binding_id: 'bnd-flux-b', provider: 'agg-b', model_id: 'flux-pro', display_name: 'Flux Pro', priority: 2, enabled: true, compatible: true },
        ],
        versions: [
          {
            id: 'rt-img-v1',
            category: 'image',
            revision: '1',
            state: 'published',
            enabled: true,
            selection_policy: 'deterministic_priority',
            ordered_binding_ids: ['bnd-flux-a', 'bnd-flux-b'],
            allow_paid_fallback_after_unknown: false,
            created_at: '2026-12-05T10:00:00Z',
            actor_id: 'admin-1',
            reason: 'Initial image route',
            config_hash: 'h'.repeat(64),
          },
        ],
        audit: [
          { action: 'route.publish', reason: 'Initial image route', actor_id: 'admin-1', created_at: '2026-12-05T10:00:00Z' },
        ],
      }],
      ['video', {
        category: 'video',
        revision: '1',
        enabled: false,
        selection_policy: 'explicit_user_choice',
        allow_paid_fallback_after_unknown: false,
        published_id: 'rt-vid-v1',
        draft_id: null,
        draft: null,
        updated_at: '2026-12-05T09:00:00Z',
        bindings: [
          { binding_id: 'bnd-veo-a', provider: 'agg-a', model_id: 'veo-2', display_name: 'Veo 2', priority: 1, enabled: true, compatible: true },
        ],
        versions: [
          {
            id: 'rt-vid-v1',
            category: 'video',
            revision: '1',
            state: 'published',
            enabled: false,
            selection_policy: 'explicit_user_choice',
            ordered_binding_ids: ['bnd-veo-a'],
            allow_paid_fallback_after_unknown: false,
            created_at: '2026-12-05T09:00:00Z',
            actor_id: 'admin-1',
            reason: 'Initial video route',
            config_hash: 'v'.repeat(64),
          },
        ],
        audit: [],
      }],
    ]);

    const modelStore = new Map([
      ['bnd-flux-a', {
        dto: {
          binding_id: 'bnd-flux-a',
          provider: 'agg-a',
          model_id: 'flux-pro',
          operation: 'generate',
          category: 'image',
          title: 'Flux Pro',
          display_name: 'Flux Pro',
          visibility: 'VISIBLE',
          visibility_version: '1',
          provider_enabled: true,
          capability_version: 'cap-a-v1',
          capability_revision: '1',
          allow_auto_approve: false,
          secret_value: RAW_SECRET,
        },
        caps: {
          published_version: 'cap-a-v1',
          draft_version: null,
          revision: '1',
          input_schema: {
            properties: {
              prompt: { type: 'string', label: 'Промпт', min_length: 1, max_length: 3000 },
            },
            required: ['prompt'],
          },
          draft_schema: null,
          form_preview: {
            fields: [
              { name: 'prompt', label: 'Промпт', type: 'string', required: true, default: '' },
            ],
          },
        },
        versions: [
          {
            id: 'cap-a-v1',
            revision: '1',
            state: 'published',
            schema: { properties: { prompt: { type: 'string', label: 'Промпт', min_length: 1, max_length: 3000 } }, required: ['prompt'] },
            created_at: '2026-12-05T09:30:00Z',
            actor_id: 'admin-1',
            reason: 'Seed capability v1',
          },
        ],
        audit: [
          { action: 'capability.publish', reason: 'Seed capability v1', actor_id: 'admin-1', created_at: '2026-12-05T09:30:00Z' },
        ],
      }],
      ['bnd-flux-b', {
        dto: {
          binding_id: 'bnd-flux-b',
          provider: 'agg-b',
          model_id: 'flux-pro',
          operation: 'generate',
          category: 'image',
          title: 'Flux Pro',
          display_name: 'Flux Pro',
          visibility: 'HIDDEN',
          visibility_version: '2',
          provider_enabled: true,
          capability_version: 'cap-b-v1',
          capability_revision: '1',
          allow_auto_approve: false,
        },
        caps: {
          published_version: 'cap-b-v1',
          draft_version: null,
          revision: '1',
          input_schema: { properties: { prompt: { type: 'string', label: 'Prompt' } }, required: ['prompt'] },
          draft_schema: null,
          form_preview: { fields: [{ name: 'prompt', label: 'Prompt', type: 'string', required: true }] },
        },
        versions: [],
        audit: [],
      }],
      ['bnd-veo-a', {
        dto: {
          binding_id: 'bnd-veo-a',
          provider: 'agg-a',
          model_id: 'veo-2',
          operation: 'generate',
          category: 'video',
          title: 'Veo 2',
          display_name: 'Veo 2',
          visibility: 'HIDDEN',
          visibility_version: '1',
          provider_enabled: true,
          capability_version: 'cap-v-v1',
          capability_revision: '1',
          allow_auto_approve: false,
        },
        caps: {
          published_version: 'cap-v-v1',
          draft_version: null,
          revision: '1',
          input_schema: { properties: { prompt: { type: 'string', label: 'Сцена' } }, required: ['prompt'] },
          draft_schema: null,
          form_preview: { fields: [{ name: 'prompt', label: 'Сцена', type: 'string', required: true }] },
        },
        versions: [],
        audit: [],
      }],
    ]);

    function routeDetailPayload(r) {
      const latestVersion = r.versions[0];
      const byId = new Map(r.bindings.map(b => [b.binding_id, b]));
      const orderedIds = latestVersion.ordered_binding_ids ?? r.bindings.map(b => b.binding_id);
      const orderedBindings = orderedIds.map(id => byId.get(id)).filter(Boolean);
      return {
        version: latestVersion,
        payload: {
          category: r.category,
          enabled: r.enabled,
          selection_policy: r.selection_policy,
          ordered_binding_ids: orderedIds,
          bindings: orderedBindings,
        },
        draft: r.draft,
        draft_id: r.draft_id,
        revision: r.revision,
        studio_enabled: r.enabled,
      };
    }

    await page.route('**/*', async route => {
      const req = route.request();
      const u = new URL(req.url());
      const p = u.pathname;
      const method = req.method();

      if (u.hostname === 'telegram.org') {
        return route.fulfill({
          contentType: 'text/javascript',
          body: "window.Telegram={WebApp:{initData:'synthetic-r114',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}",
        });
      }

      if (p.startsWith('/api/')) {
        requests.push({ method, path: p, headers: req.headers() });
        assert(!p.includes('/jobs') && !p.includes('/generate'), 'no generation calls allowed: ' + p);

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

        // Routes / Studios endpoints
        if (p === '/api/v1/admin/routes' && method === 'GET') {
          const items = [...routeStore.values()].map(r => ({
            category: r.category,
            revision: r.revision,
            enabled: r.enabled,
            selection_policy: r.selection_policy,
            bindings: r.bindings,
            published_id: r.published_id,
            draft_id: r.draft_id,
            draft: r.draft,
            updated_at: r.updated_at,
          }));
          return route.fulfill({ json: { data: { items, next_cursor: null } } });
        }

        const routeMatch = p.match(/^\/api\/v1\/admin\/routes\/([^/]+)(?:\/(draft|preview|publish|versions|rollback))?$/);
        if (routeMatch) {
          const category = decodeURIComponent(routeMatch[1]);
          const action = routeMatch[2] || '';
          const r = routeStore.get(category);
          assert(r, 'known route category: ' + category);

          if (!action && method === 'GET') {
            return route.fulfill({ json: { data: routeDetailPayload(r) } });
          }
          if (action === 'versions' && method === 'GET') {
            return route.fulfill({ json: { data: { items: r.versions, audit: r.audit, next_cursor: null } } });
          }
          if (action === 'draft' && method === 'PUT') {
            assert(req.headers()['idempotency-key'], 'PUT route draft requires Idempotency-Key');
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, r.revision);
            const draftId = 'rt-draft-' + crypto.randomUUID().slice(0, 8);
            r.draft_id = draftId;
            r.draft = {
              id: draftId,
              enabled: body.enabled,
              selection_policy: body.selection_policy,
              ordered_binding_ids: body.ordered_binding_ids,
              reason: body.reason,
            };
            return route.fulfill({ json: { data: { revision: r.revision, draft_version: draftId, draft: r.draft } } });
          }
          if (action === 'draft' && method === 'DELETE') {
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, r.revision);
            r.draft = null;
            r.draft_id = null;
            return route.fulfill({ status: 204, body: '' });
          }
          if (action === 'preview' && method === 'POST') {
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, r.revision);
            assert.equal(body.draft_version, r.draft_id);
            return route.fulfill({
              json: {
                data: {
                  preview_id: 'rt-prev-' + r.revision,
                  fingerprint: 'fp-' + r.draft_id,
                  revision: r.revision,
                  diff: { before: { enabled: r.enabled, ordered_binding_ids: r.versions[0].ordered_binding_ids }, after: r.draft },
                  affected: { category, active_bindings: r.draft.ordered_binding_ids.length },
                  form_notice: 'Изменение затронет только будущие запросы категории ' + category,
                },
              },
            });
          }
          if (action === 'publish' && method === 'POST') {
            assert(req.headers()['idempotency-key'], 'POST route publish requires Idempotency-Key');
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, r.revision);
            assert(r.draft, 'draft must exist on publish');
            const nextRev = String(Number(r.revision) + 1);
            r.revision = nextRev;
            r.enabled = r.draft.enabled;
            r.selection_policy = r.draft.selection_policy;
            const byId = new Map(r.bindings.map(b => [b.binding_id, b]));
            r.bindings = r.draft.ordered_binding_ids.map((id, i) => ({ ...byId.get(id), priority: i + 1 }));
            const verId = 'rt-' + category + '-v' + nextRev;
            r.published_id = verId;
            r.versions.unshift({
              id: verId,
              category,
              revision: nextRev,
              state: 'published',
              enabled: r.enabled,
              selection_policy: r.selection_policy,
              ordered_binding_ids: r.draft.ordered_binding_ids,
              allow_paid_fallback_after_unknown: false,
              created_at: '2026-12-05T12:00:00Z',
              actor_id: 'admin-1',
              reason: body.reason,
              config_hash: 'p'.repeat(64),
            });
            r.audit.unshift({ action: 'route.publish', reason: body.reason, actor_id: 'admin-1', created_at: '2026-12-05T12:00:00Z' });
            r.draft = null;
            r.draft_id = null;
            return route.fulfill({ json: { data: routeDetailPayload(r) } });
          }
          if (action === 'rollback' && method === 'POST') {
            assert(req.headers()['idempotency-key'], 'POST route rollback requires Idempotency-Key');
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, r.revision);
            const src = r.versions.find(v => v.id === body.source_version);
            assert(src, 'known rollback route version');
            const nextRev = String(Number(r.revision) + 1);
            r.revision = nextRev;
            r.enabled = src.enabled;
            r.selection_policy = src.selection_policy;
            const byId = new Map(r.bindings.map(b => [b.binding_id, b]));
            r.bindings = src.ordered_binding_ids.map((id, i) => ({ ...byId.get(id), priority: i + 1 }));
            const verId = 'rt-' + category + '-v' + nextRev;
            r.published_id = verId;
            r.versions.unshift({
              ...src,
              id: verId,
              revision: nextRev,
              state: 'published',
              created_at: '2026-12-05T12:10:00Z',
              reason: body.reason,
            });
            r.draft = null;
            r.draft_id = null;
            return route.fulfill({ json: { data: routeDetailPayload(r) } });
          }
        }

        // Models & Capabilities endpoints
        if (p === '/api/v1/admin/models' && method === 'GET') {
          const catFilter = u.searchParams.get('category');
          const items = [...modelStore.values()]
            .map(m => m.dto)
            .filter(d => !catFilter || d.category === catFilter);
          return route.fulfill({ json: { data: { items, next_cursor: null } } });
        }

        const modelMatch = p.match(/^\/api\/v1\/admin\/models\/([^/]+)(?:\/(capabilities|visibility))?(?:\/(draft|preview|publish|versions|rollback|confirm))?$/);
        if (modelMatch) {
          const bindingId = decodeURIComponent(modelMatch[1]);
          const section = modelMatch[2] || '';
          const action = modelMatch[3] || '';
          const entry = modelStore.get(bindingId);
          assert(entry, 'known binding_id: ' + bindingId);

          if (!section && method === 'GET') {
            return route.fulfill({ json: { data: entry.dto } });
          }
          if (section === 'visibility' && action === 'preview' && method === 'POST') {
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, entry.dto.visibility_version);
            return route.fulfill({
              json: {
                data: {
                  visibility: entry.dto.visibility,
                  desired_visibility: body.visible ? 'VISIBLE' : 'HIDDEN',
                  version: entry.dto.visibility_version,
                  request_id: 'vis-req-' + entry.dto.visibility_version,
                },
              },
            });
          }
          if (section === 'visibility' && action === 'confirm' && method === 'POST') {
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, entry.dto.visibility_version);
            entry.dto.visibility = body.visible ? 'VISIBLE' : 'HIDDEN';
            entry.dto.visibility_version = String(Number(entry.dto.visibility_version) + 1);
            return route.fulfill({ json: { data: { visibility: entry.dto.visibility, version: entry.dto.visibility_version } } });
          }
          if (section === 'capabilities' && !action && method === 'GET') {
            return route.fulfill({ json: { data: { ...entry.dto, ...entry.caps } } });
          }
          if (section === 'capabilities' && action === 'versions' && method === 'GET') {
            return route.fulfill({ json: { data: { items: entry.versions, audit: entry.audit, next_cursor: null } } });
          }
          if (section === 'capabilities' && action === 'draft' && method === 'PUT') {
            assert(req.headers()['idempotency-key'], 'PUT cap draft requires Idempotency-Key');
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, entry.caps.revision);
            const draftVer = 'cap-draft-' + crypto.randomUUID().slice(0, 8);
            entry.caps.draft_version = draftVer;
            entry.caps.draft_schema = body.schema;
            entry.caps.form_preview = body.schema;
            return route.fulfill({
              json: {
                data: {
                  revision: entry.caps.revision,
                  draft_version: draftVer,
                  schema: body.schema,
                  form_preview: body.schema,
                },
              },
            });
          }
          if (section === 'capabilities' && action === 'draft' && method === 'DELETE') {
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, entry.caps.revision);
            entry.caps.draft_version = null;
            entry.caps.draft_schema = null;
            entry.caps.form_preview = entry.caps.input_schema;
            return route.fulfill({ status: 204, body: '' });
          }
          if (section === 'capabilities' && action === 'preview' && method === 'POST') {
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, entry.caps.revision);
            assert.equal(body.draft_version, entry.caps.draft_version);
            return route.fulfill({
              json: {
                data: {
                  preview_id: 'cap-prev-' + entry.caps.revision,
                  fingerprint: 'fp-' + entry.caps.draft_version,
                  revision: entry.caps.revision,
                  diff: { before: entry.caps.input_schema, after: entry.caps.draft_schema },
                  form_preview: entry.caps.draft_schema,
                  affected_categories: [entry.dto.category],
                },
              },
            });
          }
          if (section === 'capabilities' && action === 'publish' && method === 'POST') {
            assert(req.headers()['idempotency-key'], 'POST cap publish requires Idempotency-Key');
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, entry.caps.revision);
            const nextRev = String(Number(entry.caps.revision) + 1);
            const verId = 'cap-a-v' + nextRev;
            entry.caps.revision = nextRev;
            entry.caps.published_version = verId;
            entry.caps.input_schema = entry.caps.draft_schema;
            entry.caps.form_preview = entry.caps.draft_schema;
            entry.caps.draft_version = null;
            entry.caps.draft_schema = null;
            entry.dto.capability_version = verId;
            entry.dto.capability_revision = nextRev;
            entry.versions.unshift({
              id: verId,
              revision: nextRev,
              state: 'published',
              schema: entry.caps.input_schema,
              created_at: '2026-12-05T12:05:00Z',
              actor_id: 'admin-1',
              reason: body.reason,
            });
            entry.audit.unshift({ action: 'capability.publish', reason: body.reason, actor_id: 'admin-1', created_at: '2026-12-05T12:05:00Z' });
            return route.fulfill({ json: { data: { revision: nextRev, published_version: verId, schema: entry.caps.input_schema } } });
          }
          if (section === 'capabilities' && action === 'rollback' && method === 'POST') {
            assert(req.headers()['idempotency-key'], 'POST cap rollback requires Idempotency-Key');
            const body = req.postDataJSON();
            assert.equal(body.expected_revision, entry.caps.revision);
            const src = entry.versions.find(v => v.id === body.source_version);
            assert(src, 'known cap rollback version');
            const nextRev = String(Number(entry.caps.revision) + 1);
            const verId = 'cap-a-v' + nextRev;
            entry.caps.revision = nextRev;
            entry.caps.published_version = verId;
            entry.caps.input_schema = src.schema;
            entry.caps.form_preview = src.schema;
            entry.caps.draft_version = null;
            entry.caps.draft_schema = null;
            entry.dto.capability_version = verId;
            entry.dto.capability_revision = nextRev;
            entry.versions.unshift({
              id: verId,
              revision: nextRev,
              state: 'published',
              schema: src.schema,
              created_at: '2026-12-05T12:15:00Z',
              actor_id: 'admin-1',
              reason: body.reason,
            });
            return route.fulfill({ json: { data: { revision: nextRev, published_version: verId, schema: src.schema } } });
          }
        }

        return route.fulfill({ status: 404, json: { error: { code: 'NOT_FOUND' } } });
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

    // Navigate to Настройки ИИ и API and verify all 4 buttons
    await page.click('[data-route=provider-settings]');
    for (const r of ['providers', 'studios', 'models', 'routes']) {
      assert(await page.locator(`#admin-provider-settings [data-route="${r}"]`).isVisible(), `route button ${r} visible`);
    }

    // 1. A48: Studio switches toggle -> preview -> confirm -> reload
    await page.click('[data-route=studios]');
    await page.waitForFunction(() => document.querySelector('#studios-status').textContent.includes('Переключатели студий загружены'));
    const imageCard = page.locator('#studios-list [data-studio-category="image"]');
    assert((await imageCard.textContent()).includes('Студия: Включена'));
    await imageCard.getByRole('button', { name: 'Отключить студию' }).click();
    await page.waitForSelector('#studio-toggle-panel:not([hidden])');
    await page.fill('#studio-toggle-reason', 'Плановое отключение студии изображений');
    await page.click('#studio-preview-btn');
    await page.waitForSelector('#studio-preview-box:not([hidden])');
    assert(await page.locator('#studio-confirm-publish').isDisabled(), 'studio publish disabled until checked');
    await page.check('#studio-confirm-check');
    await page.click('#studio-confirm-publish');
    await page.waitForFunction(() => document.querySelector('#studios-status').textContent.includes('обновлена и опубликована'));
    assert((await imageCard.textContent()).includes('Студия: Отключена'), 'persisted disabled state rendered after reload');

    // Responsive check on #admin-studios
    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `studios no overflow at ${width}`);
    }

    // 2. A49: Models list by category & duplicate titles distinguished by provider + binding_id
    await page.click('#admin-back');
    await page.click('[data-route=models]');
    await page.waitForFunction(() => document.querySelector('#models-status').textContent.includes('Загружено моделей'));
    await page.selectOption('#models-category', 'image');
    await page.waitForFunction(() => document.querySelectorAll('#models-list .r114-model-item').length === 2);
    const modelTexts = await page.locator('#models-list .r114-model-item').allTextContents();
    assert(modelTexts[0].includes('Flux Pro') && modelTexts[0].includes('agg-a') && modelTexts[0].includes('bnd-flux-a'));
    assert(modelTexts[1].includes('Flux Pro') && modelTexts[1].includes('agg-b') && modelTexts[1].includes('bnd-flux-b'));
    assert(!(await page.content()).includes(RAW_SECRET), 'raw secret never in DOM');

    // 3. A50: Model card & visibility preview/confirm
    await page.locator('#models-list [data-binding-id="bnd-flux-a"]').click();
    await page.waitForSelector('#model-card:not([hidden])');
    assert((await page.textContent('#model-detail')).includes('allow_auto_approve: false'));
    assert((await page.textContent('#model-visibility-current')).includes('Видима'));
    await page.fill('#model-visibility-reason', 'Скрыть модель на время проверки');
    await page.click('#model-visibility-preview-btn');
    await page.waitForSelector('#model-visibility-preview-box:not([hidden])');
    assert(await page.locator('#model-visibility-confirm-btn').isDisabled());
    await page.check('#model-visibility-confirm-check');
    await page.click('#model-visibility-confirm-btn');
    await page.waitForFunction(() => document.querySelector('#model-visibility-current').textContent.includes('Скрыта'));

    // 4. A51 & A52: Capability draft + dynamic form preview (no generation POST) + CAS publish + discard draft
    await page.click('#cap-add-field');
    const secondField = page.locator('#cap-structured-fields .r114-field-row').nth(1);
    await secondField.locator('[data-cap-field="name"]').fill('aspect_ratio');
    await secondField.locator('[data-cap-field="label"]').fill('Соотношение сторон');
    await secondField.locator('[data-cap-field="type"]').selectOption('enum');
    await secondField.locator('[data-cap-field="options"]').fill('1:1, 16:9');
    assert(await page.locator('#cap-form-preview select[data-preview-field="aspect_ratio"]').isVisible(), 'dynamic form preview updates live');
    assert(await page.locator('#cap-preview-btn').isDisabled(), 'preview disabled while dirty');

    await page.fill('#cap-reason', 'Добавить параметр aspect_ratio');
    await page.click('#cap-save-draft');
    await page.waitForFunction(() => document.querySelector('#models-status').textContent.includes('Черновик capability-схемы сохранён'));
    assert(!(await page.locator('#cap-preview-btn').isDisabled()), 'preview enabled after draft save');
    await page.click('#cap-preview-btn');
    await page.waitForSelector('#cap-publish-panel:not([hidden])');
    assert((await page.textContent('#cap-preview-diff')).includes('aspect_ratio'));
    assert(await page.locator('#cap-publish-btn').isDisabled());
    await page.check('#cap-publish-confirm');
    await page.click('#cap-publish-btn');
    await page.waitForFunction(() => document.querySelector('#models-status').textContent.includes('опубликована'));
    assert((await page.textContent('#cap-meta')).includes('cap-a-v2'));

    // Discard capability draft test
    await page.click('#cap-add-field');
    await page.fill('#cap-reason', 'Черновик для сброса');
    await page.click('#cap-save-draft');
    await page.waitForSelector('#cap-discard-btn:not([hidden])');
    await page.click('#cap-discard-btn');
    await page.waitForFunction(() => document.querySelector('#models-status').textContent.includes('сброшен'));
    assert(await page.locator('#cap-discard-btn').isHidden());

    // 5. A56 (part 1): Capability history & rollback to v1
    await page.locator('#model-cap-history .r114-history-item').last().getByRole('button').click();
    await page.waitForSelector('#model-cap-rollback-panel:not([hidden])');
    await page.fill('#cap-rollback-reason', 'Откат capability к исходной v1');
    assert(await page.locator('#cap-rollback-confirm-btn').isDisabled());
    await page.check('#cap-rollback-confirm-check');
    await page.click('#cap-rollback-confirm-btn');
    await page.waitForFunction(() => document.querySelector('#models-status').textContent.includes('Выполнен откат capability-схемы'));
    assert((await page.textContent('#cap-meta')).includes('cap-a-v3'));

    // Responsive check on #admin-models
    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `models no overflow at ${width}`);
    }

    // 6. A53, A54, A55: Route priority reorder + draft + preview + confirm publish + discard draft
    await page.click('#admin-back');
    await page.click('[data-route=routes]');
    await page.waitForFunction(() => document.querySelector('#routes-status').textContent.includes('Маршруты категорий загружены'));
    await page.locator('#routes-list [data-route-category="image"]').click();
    await page.waitForSelector('#route-editor:not([hidden])');
    assert.equal(await page.locator('#route-bindings .r114-binding-row').nth(0).getAttribute('data-binding-id'), 'bnd-flux-a');
    await page.locator('#route-bindings .r114-binding-row').nth(0).getByRole('button', { name: /Ниже/ }).click();
    assert.equal(await page.locator('#route-bindings .r114-binding-row').nth(0).getAttribute('data-binding-id'), 'bnd-flux-b');

    await page.check('#route-enabled');
    await page.fill('#route-reason', 'Повысить приоритет bnd-flux-b');
    await page.click('#route-save-draft');
    await page.waitForFunction(() => document.querySelector('#routes-status').textContent.includes('Черновик маршрута сохранён'));
    await page.click('#route-preview-btn');
    await page.waitForSelector('#route-preview-panel:not([hidden])');
    assert(await page.locator('#route-publish-btn').isDisabled());
    await page.check('#route-publish-confirm');
    await page.click('#route-publish-btn');
    await page.waitForFunction(() => document.querySelector('#routes-status').textContent.includes('опубликован'));
    assert.equal(await page.locator('#route-bindings .r114-binding-row').nth(0).getAttribute('data-binding-id'), 'bnd-flux-b');

    // Route discard draft test
    await page.locator('#route-bindings .r114-binding-row').nth(0).getByRole('button', { name: /Ниже/ }).click();
    await page.fill('#route-reason', 'Черновик маршрута для сброса');
    await page.click('#route-save-draft');
    await page.waitForSelector('#route-discard-btn:not([hidden])');
    await page.click('#route-discard-btn');
    await page.waitForFunction(() => document.querySelector('#routes-status').textContent.includes('сброшен'));
    assert.equal(await page.locator('#route-bindings .r114-binding-row').nth(0).getAttribute('data-binding-id'), 'bnd-flux-b');

    // 7. A56 (part 2): Route history & rollback to v1
    await page.locator('#route-history .r114-history-item').last().getByRole('button').click();
    await page.waitForSelector('#route-rollback-panel:not([hidden])');
    await page.fill('#route-rollback-reason', 'Откат маршрута к v1');
    await page.check('#route-rollback-confirm-check');
    await page.click('#route-rollback-confirm-btn');
    await page.waitForFunction(() => document.querySelector('#routes-status').textContent.includes('Выполнен откат маршрута'));
    assert.equal(await page.locator('#route-bindings .r114-binding-row').nth(0).getAttribute('data-binding-id'), 'bnd-flux-a');

    // 8. Error handling (409 / 422 / 503) preserves form state
    await page.fill('#route-reason', 'Preserve me on failure');
    for (const [status, code, expectedText] of [
      [409, 'STALE_REVISION', '409'],
      [422, 'INVALID_ROUTE', '422'],
      [503, 'UPSTREAM_UNAVAILABLE', '503'],
    ]) {
      nextFail = { status, code };
      await page.click('#route-save-draft');
      await page.waitForFunction(t => document.querySelector('#routes-status').textContent.includes(t), expectedText);
      assert.equal(await page.inputValue('#route-reason'), 'Preserve me on failure', `reason preserved on ${status}`);
      assert(await page.locator('#route-editor').isVisible(), `editor stays open on ${status}`);
    }

    // Responsive check on #admin-routes
    for (const width of [320, 390, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `routes no overflow at ${width}`);
    }

    // Verify zero generation requests and zero secrets leaked
    assert(requests.every(r => !r.path.includes('/jobs') && !r.path.includes('/generate')), 'zero generation calls');
    assert(!(await page.content()).includes(RAW_SECRET), 'raw secret never leaked');

    // 9. 403 revocation cleanup
    denied = true;
    await page.click('#routes-reload');
    await page.waitForFunction(() => document.querySelector('#admin-session-status').textContent.includes('отозван'));
    assert.equal(await page.textContent('#routes-list'), '');
    assert.equal(await page.textContent('#route-bindings'), '');
    assert.equal(await page.textContent('#models-list'), '');
    assert.equal(await page.textContent('#studios-list'), '');
    assert.equal(await page.inputValue('#route-reason'), '');
    assert(await page.locator('#route-editor').isHidden());
    assert.deepEqual(errors, []);

    console.log('R114 synthetic UI PASS: A48 studio toggle, A49 duplicate model binding_id/provider, A50 visibility preview/confirm, A51/A52 capability draft/dynamic preview/CAS publish/discard, A53-A55 route reorder/publish/discard, A56 capability+route rollback, 409/422/503 state preservation, 320/390/1280 responsive, 403 cleanup, 0 generation calls');
  } finally {
    await browser.close();
  }
})().catch(e => {
  console.error(e);
  process.exit(1);
});
