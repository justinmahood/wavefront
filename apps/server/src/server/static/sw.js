'use strict';

// Only intervene on failed UI navigations. Always leave device state, commands,
// streams and individual assets to the network.
const pages = new Set(['', 'home', 'advanced', 'next'].map(path => new URL(path, self.registration.scope).href));

self.addEventListener('fetch', event => {
  const { request } = event;
  if (request.method !== 'GET' || request.mode !== 'navigate') return;
  const url = new URL(request.url);
  url.search = url.hash = '';
  if (!pages.has(url.href)) return;

  event.respondWith(fetch(request).catch(() => new Response(offlinePage, {
    status: 503,
    headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' },
  })));
});

const offlinePage = `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0d0e14">
<title>Wavefront offline</title>
<style>
  body { margin: 0; min-height: 100vh; display: grid; place-items: center;
    background: #0d0e14; color: #f6f6ff; font: 16px/1.5 system-ui, sans-serif }
  main { max-width: 22rem; padding: 24px }
  h1 { font-size: 1.5rem; margin: 0 }
  p { color: #b4b4cc; margin: 12px 0 24px }
  button { font: inherit; font-weight: 600; background: #c2b9ff; color: #19142d;
    border: none; border-radius: 14px; padding: 12px 20px; cursor: pointer }
</style>
<main>
  <h1>Can’t reach Wavefront</h1>
  <p>Check that the server is running and you’re connected to its network.</p>
  <button onclick="location.reload()">Try again</button>
</main>
</html>`;
