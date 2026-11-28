/* Service worker: the site keeps opening with no internet.
   Pages: network first (5 s), then the saved copy.  Static files + uploaded media: saved copy first. */
const CACHE = 'ilmlink-v2';
const SHELL = ['/offline/', '/static/css/app.css', '/static/js/app.js', '/static/js/offline.js',
               '/static/js/chat.js', '/static/icons/icon-192.png', '/manifest.webmanifest'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => Promise.all(SHELL.map((u) => c.add(u).catch(() => {})))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

const timeout = (p, ms) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), ms))]);

// Video players ask for byte ranges; answer them from the saved full file.
async function rangeFromCache(req, hit) {
  const m = /bytes=(\d+)-(\d*)/.exec(req.headers.get('range') || '');
  if (!m) return hit;
  const buf = await hit.arrayBuffer();
  const start = parseInt(m[1], 10);
  const end = m[2] ? Math.min(parseInt(m[2], 10), buf.byteLength - 1) : buf.byteLength - 1;
  return new Response(buf.slice(start, end + 1), {
    status: 206,
    headers: { 'Content-Type': hit.headers.get('Content-Type') || 'video/mp4',
               'Content-Range': `bytes ${start}-${end}/${buf.byteLength}`, 'Content-Length': end - start + 1 },
  });
}

self.addEventListener('fetch', (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== location.origin) return;
  const p = url.pathname;
  if (p.startsWith('/manage/') || p.startsWith('/cms/') || p.startsWith('/api/') || p.startsWith('/ai/')) return;

  if (req.mode === 'navigate') {
    e.respondWith((async () => {
      const cache = await caches.open(CACHE);
      try {
        const res = await timeout(fetch(req), 5000);
        if (res.ok && res.type === 'basic') cache.put(url.pathname + url.search, res.clone());
        return res;
      } catch (err) {
        return (await cache.match(url.pathname + url.search)) || (await cache.match(url.pathname)) || (await cache.match('/offline/'));
      }
    })());
    return;
  }

  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const hit = await cache.match(url.pathname + url.search);
    if (hit) {
      if (req.headers.get('range')) return rangeFromCache(req, hit);
      if (p.startsWith('/static/')) fetch(req).then((r) => { if (r.ok) cache.put(url.pathname + url.search, r.clone()); }).catch(() => {});
      return hit;
    }
    try {
      const res = await fetch(req);
      if (res.ok && res.status === 200 && !req.headers.get('range')) cache.put(url.pathname + url.search, res.clone());
      return res;
    } catch (err) {
      return new Response('', { status: 504 });
    }
  })());
});
