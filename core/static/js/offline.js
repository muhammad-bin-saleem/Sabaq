/* Offline layer: service worker + a queue (IndexedDB) of things done offline, uploaded when the net returns. */
(function () {
  const CACHE = 'ilmlink-v1';             // must match sw.js
  const DB_NAME = 'ilmlink-offline', STORE = 'queue';
  const MAX_MEDIA = 25 * 1024 * 1024;     // do not save files bigger than 25 MB
  const uid = document.body.dataset.uid || '';

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(console.warn));
  }

  function db() {
    return new Promise((resolve, reject) => {
      const r = indexedDB.open(DB_NAME, 1);
      r.onupgradeneeded = () => r.result.createObjectStore(STORE, { keyPath: 'client_id' });
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
    });
  }
  async function tx(mode, fn) {
    const d = await db();
    return new Promise((resolve, reject) => {
      const t = d.transaction(STORE, mode);
      const out = fn(t.objectStore(STORE));
      t.oncomplete = () => resolve(out && out.result);
      t.onerror = () => reject(t.error);
    });
  }
  const addItem = (i) => tx('readwrite', (s) => s.put(i));
  const allItems = async () => (await tx('readonly', (s) => s.getAll())) || [];
  const mine = async () => (await allItems()).filter((i) => i.uid === uid);   // never upload another user's items
  const removeItem = (id) => tx('readwrite', (s) => s.delete(id));

  const csrf = () => ((document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || '');
  const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36) + Math.random().toString(36).slice(2));

  async function refreshBadges() {
    const net = document.getElementById('net-status');
    if (net) { net.textContent = navigator.onLine ? 'Online' : 'Offline'; net.className = 'net ' + (navigator.onLine ? 'online' : 'offline'); }
    const p = document.getElementById('pending');
    if (p) {
      let n = 0; try { n = (await mine()).length; } catch (e) {}
      p.hidden = n === 0; p.textContent = n + ' waiting to sync';
    }
  }

  let syncing = false;
  async function syncNow() {
    if (syncing || !navigator.onLine || !uid) return;
    syncing = true;
    try {
      const items = await mine();
      if (!items.length) return;
      const res = await fetch('/api/sync/', { method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() }, body: JSON.stringify({ items }) });
      if (!res.ok) return;
      const j = await res.json();
      for (const id of j.synced) await removeItem(id);
    } catch (e) { /* still offline: keep the queue */ }
    finally { syncing = false; refreshBadges(); }
  }

  // Save first (never lose data), then try to upload straight away.
  async function queueItem(item) {
    item.client_id = uuid(); item.uid = uid; item.created = new Date().toISOString();
    await addItem(item);
    await syncNow();
    const left = (await allItems()).some((i) => i.client_id === item.client_id);
    refreshBadges();
    return left ? 'queued' : 'synced';
  }

  // ---- "Save for offline": pages + the images/videos/files inside them ----
  async function saveForOffline(btn) {
    const urls = JSON.parse(document.getElementById('offline-urls').textContent);
    const out = document.getElementById('save-result');
    btn.disabled = true; out.textContent = ' Saving...';
    const cache = await caches.open(CACHE);
    let pages = 0, files = 0, skipped = 0;
    for (const u of urls) {
      try {
        const r = await fetch(u, { credentials: 'same-origin' });
        if (!r.ok) continue;
        const html = await r.clone().text();
        await cache.put(u, r); pages++;
        const doc = new DOMParser().parseFromString(html, 'text/html');
        const media = new Set();
        doc.querySelectorAll('img[src],video[src],source[src],iframe[data-offline-src],a[data-offline]').forEach((el) => {
          const s = el.getAttribute('src') || el.getAttribute('data-offline-src') || el.getAttribute('href');
          if (s && s.startsWith('/') && !s.startsWith('//')) media.add(s);
        });
        for (const m of media) {
          if (await cache.match(m)) continue;
          try {
            const mr = await fetch(m, { credentials: 'same-origin' });
            const size = parseInt(mr.headers.get('content-length') || '0', 10);
            if (mr.ok && size <= MAX_MEDIA) { await cache.put(m, mr); files++; } else { skipped++; }
          } catch (e) { skipped++; }
        }
      } catch (e) {}
    }
    out.textContent = ` ✅ Saved ${pages} pages and ${files} files for offline use.` + (skipped ? ` (${skipped} large files skipped)` : '');
    btn.disabled = false;
  }

  // On logout, remove saved pages so the next person on this device cannot open them.
  document.addEventListener('submit', (e) => {
    const f = e.target;
    if (f.matches && f.matches('form[action$="/logout/"]') && window.caches) {
      e.preventDefault();
      caches.delete(CACHE).finally(() => f.submit());
    }
  });

  window.addEventListener('online', () => { refreshBadges(); syncNow(); });
  window.addEventListener('offline', refreshBadges);
  window.addEventListener('load', () => {
    refreshBadges(); syncNow(); setInterval(syncNow, 20000);
    const b = document.getElementById('save-offline');
    if (b) b.addEventListener('click', () => saveForOffline(b));
  });
  window.LMS = { queueItem, syncNow };
})();
