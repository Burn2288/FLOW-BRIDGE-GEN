/* Synthetic UI/HTTP Playwright test for R1-17 (U04-U19) against a loopback mock HTTP server. */
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const { chromium } = require('playwright');

const FRONTEND_DIR = path.resolve(__dirname, '..');
const CSP = "default-src 'none'; script-src 'self' https://telegram.org; style-src 'self'; connect-src 'self'; img-src 'self' blob:; media-src 'self' blob:";
const PNG_BYTES = Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), Buffer.alloc(32)]);

function patchIndexHtml(html) {
  if (html.includes('r117-studios-user.js')) return html;
  return html.replace(
    '<script src="/assets/app.js" defer></script>',
    '<script src="/assets/app.js" defer></script><script src="/assets/r117-studios-user.js" defer></script>',
  );
}

function patchAppJs(js) {
  if (js.includes('R117StudiosUser')) return js;
  let out = js;
  out = out.replace(
    'window.R122SupportUser?.reset?.();',
    'window.R122SupportUser?.reset?.();\n  window.R117StudiosUser?.reset?.();',
  );
  out = out.replace(
    "if (activePanel === 'support') { if (window.R122SupportUser) window.R122SupportUser.load(); else void showSupport(); }",
    "window.R117StudiosUser?.init?.({ request, getToken: () => token, onAuthFailure: clearAccess, navigate: selectPanel });\n  if (activePanel === 'support') { if (window.R122SupportUser) window.R122SupportUser.load(); else void showSupport(); }\n  if (activePanel === 'studio') void window.R117StudiosUser?.renderStudiosHub?.();",
  );
  out = out.replace(
    "if (panel === 'support' && token) { if (window.R122SupportUser) window.R122SupportUser.load(); else void showSupport(); }",
    "if (panel === 'support' && token) { if (window.R122SupportUser) window.R122SupportUser.load(); else void showSupport(); }\n  if (panel === 'studio' && token) { window.R117StudiosUser?.init?.({ request, getToken: () => token, onAuthFailure: clearAccess, navigate: selectPanel }); void window.R117StudiosUser?.renderStudiosHub?.(); }\n  if (panel === 'work-library' && token) { window.R117StudiosUser?.init?.({ request, getToken: () => token, onAuthFailure: clearAccess, navigate: selectPanel }); void window.R117StudiosUser?.openLibrary?.(); }",
  );
  return out;
}

function readReqBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', c => chunks.push(c));
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

(async () => {
  let audioEnabled = false;
  let catalogueOutage = false;
  let sessionRevoked = false;
  let nextJobUncertain = false;
  let confirmCalls = 0;
  let mediaRequests = 0;
  let originalRequestBaseline = 0;

  const models = [
    {
      binding_id: 'bnd-img-1',
      id: 'fixture/flux-pro',
      title: 'Flux Pro',
      display_name: 'Flux Pro',
      category: 'image',
      operation: 'images.generate',
      price_preview_source: 'server_quote_only',
    },
    {
      binding_id: 'bnd-img-2',
      id: 'fixture/flux-pro-alt',
      title: 'Flux Pro',
      display_name: 'Flux Pro',
      category: 'image',
      operation: 'images.generate',
      price_preview_source: 'server_quote_only',
    },
    {
      binding_id: 'bnd-vid-1',
      id: 'fixture/veo-3',
      title: 'Veo 3',
      display_name: 'Veo 3',
      category: 'video',
      operation: 'video',
      price_preview_source: 'server_quote_only',
    },
    {
      binding_id: 'bnd-aud-1',
      id: 'fixture/speech-1',
      title: 'Speech Pro',
      display_name: 'Speech Pro',
      category: 'audio',
      operation: 'audio.speech',
      price_preview_source: 'server_quote_only',
    },
    {
      binding_id: 'bnd-mus-1',
      id: 'fixture/lyria-1',
      title: 'Lyria Music',
      display_name: 'Lyria Music',
      category: 'music',
      operation: 'audio.generate',
      price_preview_source: 'server_quote_only',
    },
  ];

  const capsByBinding = {
    'bnd-img-1': {
      binding_id: 'bnd-img-1',
      provider: 'fixture',
      model_id: 'fixture/flux-pro',
      operation: 'images.generate',
      category: 'image',
      title: 'Flux Pro',
      studio_enabled: true,
      model_enabled: true,
      max_uploads: 2,
      allowed_mimes: ['image/png', 'image/jpeg'],
      fields: [
        { name: 'prompt', type: 'string', widget: 'textarea', label: 'Описание (промпт)', required: true, max_length: 3000 },
        { name: 'ratio', type: 'enum', widget: 'select', label: 'Формат', required: true, default: '1:1', values: ['1:1', '16:9'] },
        { name: 'steps', type: 'integer', widget: 'integer', label: 'Шаги', required: false, default: 20, minimum: 1, maximum: 50 },
        { name: 'ref_img', type: 'files', widget: 'file', label: 'Референс', required: false, required_file: false, max_count: 2, allowed_mime: ['image/png', 'image/jpeg'] },
      ],
    },
    'bnd-vid-1': {
      binding_id: 'bnd-vid-1',
      provider: 'anymodel',
      model_id: 'fixture/veo-3',
      operation: 'video',
      category: 'video',
      title: 'Veo 3',
      studio_enabled: true,
      model_enabled: true,
      fields: [
        { name: 'prompt', type: 'string', widget: 'textarea', label: 'Сцена', required: true },
        { name: 'duration', type: 'integer', widget: 'integer', label: 'Длительность', required: true, default: 4, minimum: 4, maximum: 8 },
      ],
    },
    'bnd-aud-1': {
      binding_id: 'bnd-aud-1',
      provider: 'fixture',
      model_id: 'fixture/speech-1',
      operation: 'audio.speech',
      category: 'audio',
      title: 'Speech Pro',
      studio_enabled: true,
      model_enabled: true,
      fields: [
        { name: 'prompt', type: 'string', widget: 'textarea', label: 'Текст озвучки', required: true },
      ],
    },
    'bnd-mus-1': {
      binding_id: 'bnd-mus-1',
      provider: 'fal',
      model_id: 'fixture/lyria-1',
      operation: 'audio.generate',
      category: 'music',
      title: 'Lyria Music',
      studio_enabled: true,
      model_enabled: true,
      fields: [
        { name: 'prompt', type: 'string', widget: 'textarea', label: 'Описание трека', required: true },
      ],
    },
  };

  const quotes = new Map();
  const jobs = new Map();
  const works = Array.from({ length: 6 }, (_, i) => ({
    id: `work-img-${i + 1}`,
    kind: 'image',
    prompt: `Пейзаж #${i + 1}`,
    excerpt: `Пейзаж #${i + 1}`,
    created_at: `2026-12-06T10:0${i}:00Z`,
    model: { binding_id: 'bnd-img-1', model_id: 'fixture/flux-pro', title: 'Flux Pro' },
    inputs: { prompt: `Пейзаж #${i + 1}`, ratio: '16:9', steps: 24 },
    price: { amount: '15', unit: 'darkflow_token', funding: 'paid', source: 'quote' },
    media: { state: 'available', download_path: `/api/v1/works/image/work-img-${i + 1}` },
  }));

  const server = http.createServer(async (req, res) => {
    const u = new URL(req.url, 'http://127.0.0.1');
    const p = u.pathname;
    const method = req.method;

    const sendJson = (status, data) => {
      res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify(data));
    };
    const sendEnv = (status, data) => sendJson(status, { data, request_id: crypto.randomUUID() });
    const sendErr = (status, code, message) => sendJson(status, { error: { code, message }, request_id: crypto.randomUUID() });

    if (!p.startsWith('/api/')) {
      const file = p === '/' ? 'index.html' : p.replace(/^\/assets\//, '');
      const full = path.join(FRONTEND_DIR, file);
      if (!fs.existsSync(full) || !fs.statSync(full).isFile()) {
        res.writeHead(404);
        res.end('Not found');
        return;
      }
      let body = fs.readFileSync(full);
      let ctype = 'text/html; charset=utf-8';
      if (file.endsWith('.js')) {
        ctype = 'application/javascript; charset=utf-8';
        if (file === 'app.js') body = Buffer.from(patchAppJs(body.toString('utf8')), 'utf8');
      } else if (file.endsWith('.css')) {
        ctype = 'text/css; charset=utf-8';
      } else if (file === 'index.html') {
        body = Buffer.from(patchIndexHtml(body.toString('utf8')), 'utf8');
      }
      res.writeHead(200, { 'Content-Type': ctype, 'Content-Security-Policy': CSP });
      res.end(body);
      return;
    }

    if (p === '/api/v1/session') {
      return sendJson(200, { token: 'synthetic-user-token', expires_in: 3600 });
    }
    if (sessionRevoked) {
      return sendErr(401, 'SESSION_EXPIRED', 'Сессия отозвана.');
    }
    // The redesigned shared header reads existing support data for its answer badge.
    if (p === '/api/v1/support' && method === 'GET') return sendJson(200, { data: { items: [], next_cursor: null } });
    if (p === '/api/v1/wallet') return sendJson(200, { available: '500', reserved: '0' });
    if (p === '/api/v1/settings') return sendJson(200, { theme: 'dark' });
    if (p === '/api/v1/stars/payments') return sendJson(200, { payments: [], checkout_enabled: false, has_more: false });
    if (p === '/api/v1/payment-gateways') return sendJson(200, { gateways: [], topup_enabled: false });

    if (p === '/api/v1/catalogue') {
      if (catalogueOutage) return sendErr(503, 'SERVICE_UNAVAILABLE', 'Каталог временно недоступен.');
      const studios = [
        { category: 'image', title: 'Фото', enabled: true, model_count: 2, empty_reason: null },
        { category: 'video', title: 'Видео', enabled: true, model_count: 1, empty_reason: null },
        { category: 'audio', title: 'Озвучка текста', enabled: audioEnabled, model_count: audioEnabled ? 1 : 0, empty_reason: audioEnabled ? null : 'Студия временно отключена. Ранее созданные работы доступны в библиотеке.' },
        { category: 'music', title: 'Музыка', enabled: true, model_count: 1, empty_reason: null },
      ];
      const activeModels = models.filter(m => m.category !== 'audio' || audioEnabled);
      return sendJson(200, { models: activeModels, availability: {}, studios, price_preview_source: 'server_quote_only' });
    }

    const capMatch = p.match(/^\/api\/v1\/models\/([^/]+)\/capabilities$/);
    if (capMatch && method === 'GET') {
      const cap = capsByBinding[decodeURIComponent(capMatch[1])];
      if (!cap) return sendErr(404, 'NOT_FOUND', 'Модель не найдена.');
      return sendEnv(200, cap);
    }

    if (p === '/api/v1/uploads' && method === 'POST') {
      const buf = await readReqBody(req);
      const rawText = buf.toString('latin1');
      assert(rawText.includes('name="purpose"') && rawText.includes('generation'), 'upload purpose=generation');
      if (rawText.includes('.svg') || rawText.includes('<svg')) {
        return sendErr(415, 'UNSUPPORTED_MEDIA_TYPE', 'Формат SVG запрещён.');
      }
      const uid = crypto.randomUUID();
      return sendEnv(201, {
        upload_id: uid,
        media_ref: 'owned_upload:' + uid,
        purpose: 'generation',
        mime_type: 'image/png',
        byte_size: 40,
        filename: 'ref.png',
      });
    }

    if (p === '/api/v1/quotes' && method === 'POST') {
      const body = JSON.parse((await readReqBody(req)).toString('utf8'));
      const qid = crypto.randomUUID();
      const q = {
        id: qid,
        quote_id: qid,
        binding_id: body.binding_id,
        model_title: capsByBinding[body.binding_id]?.title || 'Flux Pro',
        total_cost: '15',
        unit: 'darkflow_token',
        expires_at: '2026-12-06T12:00:00Z',
        params: body.params,
      };
      quotes.set(qid, q);
      return sendEnv(201, q);
    }

    const qCancelMatch = p.match(/^\/api\/v1\/quotes\/([^/]+)\/cancel$/);
    if (qCancelMatch && method === 'POST') {
      const qid = decodeURIComponent(qCancelMatch[1]);
      return sendEnv(200, { quote_id: qid, state: 'cancelled' });
    }

    if (p === '/api/v1/jobs' && method === 'POST') {
      confirmCalls++;
      const body = JSON.parse((await readReqBody(req)).toString('utf8'));
      assert(req.headers['idempotency-key'], 'Idempotency-Key required');
      const q = quotes.get(body.quote_id);
      assert(q, 'known quote');
      const unc = nextJobUncertain;
      nextJobUncertain = false;
      const job = {
        id: q.id,
        job_id: q.id,
        quote_id: q.id,
        category: 'image',
        state: unc ? 'uncertain' : 'queued',
        reconciliation_required: unc,
        can_cancel: !unc,
        quoted_cost: '15',
        charged_cost: unc ? '0' : '0',
        refunded_cost: '0',
      };
      jobs.set(job.id, job);
      return sendEnv(201, job);
    }

    const jobCancelMatch = p.match(/^\/api\/v1\/jobs\/([^/]+)\/cancel$/);
    if (jobCancelMatch && method === 'POST') {
      const j = jobs.get(decodeURIComponent(jobCancelMatch[1]));
      if (!j || !j.can_cancel) return sendErr(409, 'CANCEL_NOT_ALLOWED', 'Отмена невозможна.');
      j.state = 'cancelled';
      j.can_cancel = false;
      return sendEnv(200, { ...j, cancelled: true });
    }

    const jobMatch = p.match(/^\/api\/v1\/jobs\/([^/]+)$/);
    if (jobMatch && method === 'GET') {
      const j = jobs.get(decodeURIComponent(jobMatch[1]));
      if (!j) return sendErr(404, 'NOT_FOUND', 'Задание не найдено.');
      return sendEnv(200, j);
    }
    if (p === '/api/v1/jobs' && method === 'GET') {
      return sendJson(200, { jobs: [...jobs.values()] });
    }

    if (p === '/api/v1/works' && method === 'GET') {
      if (!u.searchParams.has('kind')) {
        return sendJson(200, { works: [] });
      }
      const kind = u.searchParams.get('kind');
      const limit = Number(u.searchParams.get('limit') || '5');
      assert(limit <= 5, 'works limit <= 5');
      const cursor = u.searchParams.get('cursor');
      const filtered = works.filter(w => w.kind === kind);
      const offset = cursor === 'p2' ? 5 : 0;
      const slice = filtered.slice(offset, offset + limit);
      const nextCursor = offset + limit < filtered.length ? 'p2' : null;
      return sendJson(200, { items: slice, next_cursor: nextCursor, categories: [
        { kind: 'image', title: 'Фото' },
        { kind: 'video', title: 'Видео' },
        { kind: 'audio', title: 'Озвучка текста' },
        { kind: 'music', title: 'Музыка' },
      ] });
    }

    const metaMatch = p.match(/^\/api\/v1\/works\/([^/]+)\/([^/]+)\/metadata$/);
    if (metaMatch && method === 'GET') {
      const w = works.find(x => x.kind === metaMatch[1] && x.id === metaMatch[2]);
      if (!w) return sendErr(404, 'NOT_FOUND', 'Работа не найдена.');
      return sendJson(200, w);
    }

    const tlMatch = p.match(/^\/api\/v1\/works\/([^/]+)\/([^/]+)\/timeline$/);
    if (tlMatch && method === 'GET') {
      return sendJson(200, { events: [{ status: 'queued', created_at: '2026-12-06T10:00:00Z' }, { status: 'succeeded', created_at: '2026-12-06T10:00:05Z' }] });
    }

    const repMatch = p.match(/^\/api\/v1\/works\/([^/]+)\/([^/]+)\/repeat$/);
    if (repMatch && method === 'POST') {
      const w = works.find(x => x.kind === repMatch[1] && x.id === repMatch[2]);
      return sendJson(200, {
        draft: { category: w.kind, binding_id: w.model.binding_id, inputs: w.inputs },
        warnings: ['Историческая цена не переносится; нажмите «Рассчитать стоимость».'],
      });
    }

    const mediaMatch = p.match(/^\/api\/v1\/works\/([^/]+)\/([^/]+)$/);
    if (mediaMatch && method === 'GET') {
      mediaRequests++;
      res.writeHead(200, { 'Content-Type': 'image/png' });
      res.end(PNG_BYTES);
      return;
    }

    sendErr(404, 'NOT_FOUND', 'Unknown endpoint: ' + p);
  });

  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  const baseUrl = `http://127.0.0.1:${port}`;

  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROMIUM_PATH,
    args: ['--no-sandbox'],
  });

  try {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push('pageerror: ' + e.message));
    page.on('console', msg => {
      if (msg.type() === 'error' && !/^Failed to load resource: the server responded with a status of (401|403|415|503)\b/.test(msg.text())) {
        errors.push('console.error: ' + msg.text());
      }
    });

    await page.route('https://telegram.org/**', route => route.fulfill({
      contentType: 'application/javascript',
      body: "window.fixtureBack={visible:false,callback:null};window.Telegram={WebApp:{initData:'synthetic-r117-init',ready(){},onEvent(){},safeAreaInset:{top:8,bottom:12},contentSafeAreaInset:{top:16,bottom:8},BackButton:{show(){fixtureBack.visible=true},hide(){fixtureBack.visible=false},onClick(f){fixtureBack.callback=f}}}};",
    }));

    await page.goto(baseUrl + '/');
    await page.waitForFunction(() => document.querySelector('#status')?.textContent?.includes('Подключено'));

    // Home recent opens an actual owned viewer and restores source scroll/focus via shared Back.
    const homeRecent = page.locator('#fb-home-recent-list .fb-recent-open').first();
    await homeRecent.waitFor();
    await homeRecent.scrollIntoViewIfNeeded();
    await page.evaluate(() => window.scrollBy(0, 40));
    const sourceScroll = await page.evaluate(() => window.scrollY);
    assert(sourceScroll > 0, 'home source scroll exercised');
    await homeRecent.click();
    await page.waitForSelector('#r117-work-detail img[src^="blob:"]');
    await page.locator('#work-library > .fb-subhead .fb-back-btn').click();
    await page.waitForFunction(scroll => !document.querySelector('#home').hidden && Math.abs(window.scrollY - scroll) <= 1, sourceScroll);
    assert(await homeRecent.evaluate(el => document.activeElement === el), 'home recent focus restored');
    originalRequestBaseline = mediaRequests;

    // 1. Outage test (503) -> honest error + retry without fake zero balance
    catalogueOutage = true;
    await page.locator('.fb-bottom-nav [data-nav-panel=studio]').click();
    await page.waitForFunction(() => document.querySelector('#r117-studios-host')?.textContent?.includes('Не удалось') || document.querySelector('#r117-studios-host')?.textContent?.includes('временно недоступен'));
    catalogueOutage = false;
    await page.locator('#r117-studios-host').getByRole('button', { name: 'Повторить' }).click();
    await page.waitForSelector('#r117-studio-grid');

    // 2. All 4 studios present; disabled audio shows honest disabled reason
    for (const cat of ['image', 'video', 'audio', 'music']) {
      assert(await page.locator(`[data-r117-studio="${cat}"]`).isVisible(), `studio ${cat} visible`);
    }
    await page.locator('[data-r117-studio="audio"]').click();
    await page.waitForFunction(() => document.querySelector('#r117-studio-status')?.textContent?.includes('отключена'));
    await page.locator('#studio > .fb-subhead .fb-back-btn').click();
    await page.waitForSelector('#r117-studio-grid');

    // Open video & music studios briefly to verify all 4 categories reachable
    await page.locator('[data-r117-studio="video"]').click();
    await page.waitForSelector('#r117-model-select');
    assert.equal(await page.inputValue('#r117-model-select'), 'bnd-vid-1');
    await page.locator('#studio > .fb-subhead .fb-back-btn').click();
    await page.locator('[data-r117-studio="music"]').click();
    await page.waitForSelector('#r117-model-select');
    assert.equal(await page.inputValue('#r117-model-select'), 'bnd-mus-1');
    await page.locator('#studio > .fb-subhead .fb-back-btn').click();

    // 3. Image studio: duplicate model titles disambiguated by binding_id, no aggregator step
    await page.locator('[data-r117-studio="image"]').click();
    await page.waitForSelector('#r117-model-select');
    const itemsText = await page.locator('#r117-model-select option').allTextContents();
    assert.equal(itemsText.length, 2);
    assert(itemsText[0].includes('bnd-img-1') && itemsText[1].includes('bnd-img-2'));

    await page.waitForSelector('#r117-model-select');
    await page.selectOption('#r117-model-select', 'bnd-img-1');
    await page.waitForSelector('#r117-capability-form');

    // 4. Upload UX: invalid SVG -> 415 error; valid PNG -> metadata shown
    await page.setInputFiles('#r117-upload-ref_img', { name: 'bad.svg', mimeType: 'image/svg+xml', buffer: Buffer.from('<svg></svg>') });
    await page.waitForFunction(() => document.querySelector('#r117-upload-status-ref_img')?.textContent?.includes('SVG') || document.querySelector('#r117-upload-status-ref_img')?.textContent?.includes('Формат'));
    await page.setInputFiles('#r117-upload-ref_img', { name: 'ref.png', mimeType: 'image/png', buffer: PNG_BYTES });
    await page.waitForFunction(() => document.querySelector('#r117-upload-status-ref_img')?.textContent?.includes('ref.png') && document.querySelector('#r117-upload-status-ref_img')?.textContent?.includes('image/png'));

    // 5. Quote -> input edit invalidates quote -> Back preserves draft -> Cancel quote
    await page.fill('#r117-field-prompt', 'горы на закате');
    // A keyboard-sized viewport must leave the active editor above fixed navigation.
    await page.setViewportSize({ width: 390, height: 470 });
    await page.locator('#r117-field-prompt').focus();
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert(await page.locator('#r117-field-prompt').evaluate(editor => {
      const rect = editor.getBoundingClientRect();
      const header = document.querySelector('.fb-header').getBoundingClientRect();
      const footer = document.querySelector('.fb-bottom-nav').getBoundingClientRect();
      return rect.top >= header.bottom && rect.bottom <= footer.top;
    }), 'focused prompt stays between persistent header and footer');
    await page.setViewportSize({ width: 390, height: 844 });
    // Attachment overlay preserves the draft, explains unavailable reuse and closes with Escape.
    await page.locator('#r117-capability-form').getByRole('button', { name: '+ Вложение' }).click();
    await page.locator('#fb-attach-sheet-backdrop').getByRole('button', { name: 'Из студии', exact: true }).click();
    assert((await page.textContent('#fb-attach-sheet-backdrop')).includes('пока нельзя использовать'));
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#fb-attach-sheet-backdrop').count(), 0);
    assert.equal(await page.inputValue('#r117-field-prompt'), 'горы на закате');
    assert.equal(mediaRequests, originalRequestBaseline, 'recent cards never automatically download original media');
    await page.locator('.fb-composer-parameters summary').click();
    await page.fill('#r117-field-steps', '60');
    await page.locator('.fb-composer-parameters summary').click();
    await page.click('#r117-quote-btn');
    assert(await page.locator('.fb-composer-parameters').evaluate(el => el.open), 'invalid hidden parameter opens its panel');
    assert(await page.locator('#r117-quote-box').isHidden(), 'invalid parameters do not quote');
    await page.fill('#r117-field-steps', '28');
    await page.click('#r117-quote-btn');
    await page.waitForSelector('#r117-quote-box:not([hidden])');
    assert((await page.textContent('#r117-quote-box')).includes('15 darkflow_token'));

    // Input change clears U12 quote
    await page.fill('#r117-field-prompt', 'горы на рассвете');
    assert(await page.locator('#r117-quote-box').isHidden(), 'editing input clears U12 quote');

    // Back & re-enter preserves draft
    await page.locator('#studio > .fb-subhead .fb-back-btn').click();
    await page.locator('[data-r117-studio="image"]').click();
    await page.waitForSelector('#r117-model-select');
    await page.selectOption('#r117-model-select', 'bnd-img-1');
    await page.waitForSelector('#r117-capability-form');
    assert.equal(await page.inputValue('#r117-field-prompt'), 'горы на рассвете');
    assert.equal(await page.inputValue('#r117-field-steps'), '28');
    assert((await page.textContent('#r117-upload-list-ref_img')).includes('ref.png'));

    // Cancel quote
    await page.click('#r117-quote-btn');
    await page.waitForSelector('#r117-quote-box:not([hidden])');
    await page.click('#r117-cancel-quote-btn');
    await page.locator('#r117-quote-box').waitFor({ state: 'hidden' });

    // 6. Confirm -> U13 queued job -> Cancel queued job
    await page.click('#r117-quote-btn');
    await page.waitForSelector('#r117-confirm-job-btn');
    await page.click('#r117-confirm-job-btn');
    await page.waitForSelector('#r117-job-card');
    assert((await page.textContent('#r117-job-card')).includes('В очереди'));
    await page.click('#r117-job-cancel');
    await page.waitForFunction(() => document.querySelector('#r117-job-card')?.textContent?.includes('Отменено'));
    assert.equal(await page.locator('#r117-job-cancel').count(), 0);

    // A server-confirmed completion becomes a media-first assistant message, without a duplicate reply.
    const completed = [...jobs.values()].at(-1);
    Object.assign(completed, { state: 'succeeded', work_id: works[0].id, demo: true, can_cancel: false });
    await page.click('#r117-job-refresh');
    await page.waitForSelector('#r117-inline-job-host #r117-job-card[data-state="succeeded"] img[src^="blob:"]');
    const readyText = await page.textContent('#r117-job-card');
    assert(readyText.includes('Готово') && readyText.includes('DEMO-режим'));
    assert(!readyText.includes('succeeded'), 'raw canonical state belongs in dataset, not the user reply');
    assert(readyText.includes('Котировка: 15 darkflow_token') && readyText.includes('Списано: 0') && readyText.includes('Возвращено: 0'), 'financial facts preserved');
    assert.equal(await page.locator('#r117-job-card .fb-job-financial-details').evaluate(el => el.open), false, 'financial details collapsed');
    assert(await page.locator('#r117-job-card').evaluate(el => {
      const media = el.querySelector('.fb-viewer-media-box');
      const details = el.querySelector('.fb-job-financial-details');
      return Boolean(media.compareDocumentPosition(details) & Node.DOCUMENT_POSITION_FOLLOWING);
    }), 'actual media precedes financial metadata');
    assert.equal(await page.locator('.fb-dialog-feed .fb-dialog-bubble[data-role="assistant"]').count(), 0, 'current assistant result has one visible reply');
    assert(await page.locator('#r117-job-card').getByRole('button', { name: 'Скачать файл' }).isVisible(), 'completed inline media is downloadable');

    // 7. Uncertain job -> honest reconciliation notice, no cancel button
    await page.locator('#r117-job-card').getByRole('button', { name: '← К студиям' }).click();
    await page.locator('[data-r117-studio="image"]').click();
    await page.waitForSelector('#r117-model-select');
    await page.selectOption('#r117-model-select', 'bnd-img-1');
    await page.fill('#r117-field-prompt', 'проверка uncertain');
    await page.click('#r117-quote-btn');
    await page.waitForSelector('#r117-confirm-job-btn');
    nextJobUncertain = true;
    await page.click('#r117-confirm-job-btn');
    await page.waitForSelector('#r117-job-card');
    const uncText = await page.textContent('#r117-job-card');
    assert(uncText.includes('Результат уточняется') && uncText.includes('не запускайте повторно'));
    assert.equal(await page.locator('#r117-job-cancel').count(), 0);

    // 8. Library U14-U19: exact tab order, max 5/page, historical price, timeline, repeat -> new draft (no auto-confirm)
    await page.locator('#r117-job-card').getByRole('button', { name: '← К студиям' }).click();
    originalRequestBaseline = mediaRequests;
    await page.click('#r117-open-library');
    await page.waitForSelector('#r117-library-tabs');
    const tabLabels = await page.locator('#r117-library-tabs button').allTextContents();
    assert.deepEqual(tabLabels, ['Все', 'Фото', 'Видео', 'Озвучка', 'Музыка']);
    assert.equal(mediaRequests, originalRequestBaseline, 'mixed library never automatically downloads original media');
    assert(await page.locator('.fb-date-group').count() > 0, 'actual works grouped by date');
    await page.locator('[data-r117-library-tab="image"]').click();
    await page.waitForFunction(() => document.querySelectorAll('#r117-library-list li').length === 5);
    assert.equal(await page.locator('#r117-library-list li').count(), 5);
    await page.locator('#r117-library-host').getByRole('button', { name: 'Следующая' }).click();
    await page.waitForFunction(() => document.querySelectorAll('#r117-library-list li').length === 1);

    await page.locator('#r117-library-list li').first().getByRole('button', { name: 'Предпросмотр', exact: true }).click();
    await page.waitForSelector('#r117-library-list img[src^="blob:"]');
    assert.equal(mediaRequests, originalRequestBaseline + 1, 'preview download requires an explicit action');
    await page.locator('#r117-library-list li').first().getByRole('button').first().click();
    await page.waitForSelector('#r117-work-detail');
    assert((await page.textContent('#r117-work-detail')).includes('15 darkflow_token'));
    await page.locator('#r117-work-detail').getByRole('button', { name: 'Таймлайн' }).click();
    await page.waitForFunction(() => document.querySelector('#r117-work-detail')?.textContent?.includes('succeeded'));
    await page.locator('#r117-work-detail').getByRole('button', { name: 'Открыть результат' }).click();
    await page.waitForSelector('#r117-work-detail img[src^="blob:"]');

    const beforeRepeatConfirms = confirmCalls;
    await page.click('#r117-work-repeat');
    await page.waitForSelector('#r117-capability-form');
    assert.equal(await page.inputValue('#r117-field-prompt'), 'Пейзаж #6');
    assert(await page.locator('#r117-quote-box').isHidden(), 'repeat never auto-quotes or auto-confirms');
    assert.equal(confirmCalls, beforeRepeatConfirms, 'repeat never auto-confirms');

    // 9. Responsive checks (390x844 and 1280x800) + zero token/initData in draft storage
    for (const vp of [{ width: 390, height: 844 }, { width: 1280, height: 800 }]) {
      await page.setViewportSize(vp);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `no overflow at ${vp.width}x${vp.height}`);
    }
    const storageCheck = await page.evaluate(() => {
      const bad = [];
      for (const store of [localStorage, sessionStorage]) {
        for (let i = 0; i < store.length; i++) {
          const k = store.key(i);
          const v = store.getItem(k) || '';
          if (k.startsWith('r117.') && /(bearer|initData|synthetic-user-token)/i.test(k + v)) bad.push(k);
          if (v.includes('synthetic-r117-init')) bad.push('initData:' + k);
        }
      }
      return bad;
    });
    assert.deepEqual(storageCheck, [], 'zero credentials or initData in web storage');

    // 10. Revoked session (401) halts, resets UI, prompts re-login, never auto-confirms
    sessionRevoked = true;
    await page.click('#r117-quote-btn');
    await page.waitForFunction(() => document.querySelector('#status')?.textContent?.includes('Telegram') || document.querySelector('#status')?.dataset?.error === 'true');
    assert.equal(await page.textContent('#r117-studios-host'), '');
    assert.equal(await page.locator('#r117-job-card').count(), 0, 'inline and standalone job UI cleared');
    assert.equal(await page.locator('#r117-job-host').allTextContents().then(values => values.join('')), '');
    assert.equal(await page.textContent('#r117-library-host'), '');
    assert.equal(confirmCalls, beforeRepeatConfirms, 'no confirm after 401 revocation');
    assert.deepEqual(errors, [], 'zero page/console errors: ' + errors.join('; '));

    console.log('R117 synthetic UI PASS: 4 studios + disabled/empty, dynamic schema + owned upload, quote invalidation + draft persistence, U13 cancel/uncertain, library U14-U19 max-5/timeline/repeat, 503 outage, 401 revocation cleanup, 390x844 & 1280x800, 0 credential leaks');
  } finally {
    await browser.close();
    server.close();
  }
})().catch(err => {
  console.error(err);
  process.exit(1);
});
