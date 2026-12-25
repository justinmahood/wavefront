'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

function run(file, context) {
  const path = require.resolve('../apps/server/src/server/static/' + file);
  vm.runInNewContext(fs.readFileSync(path, 'utf8'), context);
}

function openPage({ embedded = false, secure = true, standalone = false } = {}) {
  const window = new EventTarget();
  window.top = embedded ? {} : window;
  window.isSecureContext = secure;
  window.matchMedia = () => ({ matches: standalone });
  const button = { hidden: true };
  const registrations = [];
  run('pwa.js', {
    window, location: { protocol: secure ? 'https:' : 'http:' },
    document: { getElementById: () => button },
    navigator: { serviceWorker: { register: async url => registrations.push(url) } },
  });
  return { window, button, registrations };
}

test('install uses the browser prompt once and disappears after installation', async () => {
  const { window, button, registrations } = openPage();
  assert.deepEqual(registrations, ['./sw.js']);
  assert.ok(button.hidden);
  let calls = 0;
  const offer = () => window.dispatchEvent(Object.assign(new Event('beforeinstallprompt'), {
    prompt: async () => { calls++; },
  }));
  offer();
  assert.equal(button.hidden, false);
  assert.equal(calls, 0);
  await button.onclick();
  assert.equal(calls, 1);
  assert.ok(button.hidden);
  offer();
  window.dispatchEvent(new Event('appinstalled'));
  assert.ok(button.hidden);
});

test('embedded panels and insecure origins skip registration, installed windows skip prompts', () => {
  for (const options of [{ embedded: true }, { secure: false }, { standalone: true }]) {
    const { window, button, registrations } = openPage(options);
    window.dispatchEvent(new Event('beforeinstallprompt'));
    assert.ok(button.hidden);
    assert.equal(registrations.length, options.standalone ? 1 : 0);
  }
});

test('only failed Wavefront page navigations get the retry page', async () => {
  const scope = 'https://example.org/lights/';
  const self = new EventTarget();
  self.registration = { scope };
  let online = true;
  const reply = new Response('Server response', { status: 403 });
  run('sw.js', { self, URL, Response, fetch: async () => {
    if (!online) throw new TypeError('offline');
    return reply;
  } });
  function request(path, mode = 'navigate', method = 'GET') {
    let result;
    self.dispatchEvent(Object.assign(new Event('fetch'), {
      request: { url: new URL(path, scope).href, mode, method },
      respondWith(response) { result = response; },
    }));
    return result;
  }
  assert.equal(await request(''), reply);
  online = false;
  for (const path of ['', 'home', 'advanced', 'next?tool=designer']) {
    const response = await request(path);
    assert.equal(response.status, 503);
    assert.match(await response.text(), /Try again/);
  }
  for (const path of ['api/info', 'ws', 'static/app.js', '/next', 'https://example.net/lights/']) {
    assert.equal(request(path), undefined);
  }
  assert.equal(request('', 'cors'), undefined);
  assert.equal(request('', 'navigate', 'POST'), undefined);
  assert.equal(request('api/playback', 'cors', 'POST'), undefined);
});
