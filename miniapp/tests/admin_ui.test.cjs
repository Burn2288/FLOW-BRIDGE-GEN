const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {webcrypto} = require('node:crypto');

const response = (data, status = 200) => new Response(JSON.stringify(data), {status, headers: {'Content-Type': 'application/json'}});
async function until(predicate) {
  const deadline = Date.now() + 5000;
  while (Date.now() < deadline) {
    if (predicate()) return;
    await new Promise(resolve => setTimeout(resolve, 10));
  }
  assert.fail('condition was not reached');
}

test('operator tools remain usable when the aggregate report fails and disappear on access denial', async () => {
  const elements = new Map();
  const element = selector => {
    if (!elements.has(selector)) elements.set(selector, {
      hidden: false, disabled: false, dataset: {}, children: [], textContent: '',
      replaceChildren(...children) { this.children = children; },
      append(...children) { this.children.push(...children); },
      setAttribute(name, value) { this[name] = value; },
      removeAttribute(name) { delete this[name]; },
      focus() {},
    });
    return elements.get(selector);
  };
  const panels = ['catalogue', 'library', 'balance', 'settings', 'referral', 'administration'];
  const tabs = panels.map(panel => Object.assign(element(`tab:${panel}`), {dataset: {panel}}));
  const document = {querySelector: element, getElementById: element,
    querySelectorAll: selector => selector === '[data-panel]' ? tabs : selector === 'main > section' ? panels.map(panel => Object.assign(element(panel), {id:panel})) : [],
    createElement: () => element(`created:${elements.size}`)};
  let reportStatus = 503;
  let catalogueRequested = false;
  async function fetch(url, options = {}) {
    if (url === '/api/v1/session') {
      const body = JSON.parse(options.body);
      assert.equal(options.method, 'POST');
      assert.equal(body.requested_scope, 'user');
      assert.equal(body.origin, 'https://flowgen.jcmir.ru');
      return response({token: 'fixture'});
    }
    if (url === '/api/v1/catalogue') { catalogueRequested = true; return response({models: [], availability: {}}); }
    if (url === '/api/v1/wallet') return response({available:'0',reserved:'0'});
    if (url === '/api/v1/works?page=0') return response({works:[]});
    if (url === '/api/v1/settings') return response({theme: 'dark'});
    if (url === '/api/v1/admin/capabilities') return response({role: 'OWNER_ADMIN', capabilities: ['operations.read', 'support.operate']});
    if (url === '/api/v1/admin/support') return response({tickets: []});
    if (url.startsWith('/api/v1/admin/objects/users?')) return response({items: [], has_more: false, truncated: false});
    if (url.startsWith('/api/v1/admin/operations?')) return response({}, reportStatus);
    assert.fail(`unexpected request ${url}`);
  }
  const context = vm.createContext({window: {Telegram: {WebApp: {initData: 'fixture', ready() {}}}, scrollTo() {}}, document, fetch,
    location: {origin: 'https://flowgen.jcmir.ru'},
    crypto: webcrypto, TextEncoder, Promise, setImmediate, URLSearchParams,
    history: {state: {}, replaceState(state) { this.state = state; }},
    sessionStorage: {getItem: () => null, setItem() {}, removeItem() {}}});
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../frontend/app.js'), 'utf8'), context);
  await until(() => catalogueRequested);
  // R1 removed the public user→administration navigation. This regression unit
  // still exercises the retained legacy operator renderer and its denial cleanup.
  vm.runInContext("activePanel = 'administration'; void showAdministration();", context);
  await until(() => element('#admin-status').textContent.includes('Обзор недоступен'));
  assert.equal(element('#admin-report').children.length, 2, 'support and object panels must remain on a reporting outage');
  reportStatus = 403;
  element('#admin-reload').onclick();
  await until(() => element('#admin-status').textContent === 'Административный раздел недоступен.');
  assert.equal(vm.runInContext('token', context), 'fixture', 'admin-only denial must preserve the independent user session');
  assert.equal(element('#admin-report').children.length, 0, 'access denial must clear privileged controls');
});
