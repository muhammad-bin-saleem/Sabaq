/* UI behaviour: menu, theme, counters, ripple, tabs, filters, role toggle. */
(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} },
  };

  // ---- theme ----
  const apply = (t) => { document.documentElement.dataset.theme = t; };
  apply(store.get('theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));
  $$('[data-theme-toggle]').forEach((b) => b.addEventListener('click', () => {
    const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    apply(t); store.set('theme', t);
  }));

  // ---- mobile menu ----
  const mb = $('#menu-btn');
  if (mb) mb.addEventListener('click', () => document.body.classList.toggle('menu-open'));
  const sc = $('#scrim');
  if (sc) sc.addEventListener('click', () => document.body.classList.remove('menu-open'));

  // ---- stagger reveal ----
  $$('.grid > *, .list > *, .reveal-group > *').forEach((el, i) => {
    if (!el.classList.contains('reveal')) { el.classList.add('reveal'); el.style.setProperty('--i', Math.min(i, 10)); }
  });

  // ---- animated counters ----
  $$('[data-count]').forEach((el) => {
    const target = parseInt(el.dataset.count, 10); if (isNaN(target)) return;
    const suffix = el.dataset.suffix || ''; const t0 = performance.now(); const dur = 900;
    const tick = (t) => {
      const p = Math.min(1, (t - t0) / dur); const e = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(target * e) + suffix;
      if (p < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });

  // ---- button ripple ----
  document.addEventListener('click', (e) => {
    const b = e.target.closest('.btn'); if (!b) return;
    const r = b.getBoundingClientRect(); const d = Math.max(r.width, r.height);
    const s = document.createElement('span'); s.className = 'ripple';
    s.style.cssText = `width:${d}px;height:${d}px;left:${e.clientX - r.left - d / 2}px;top:${e.clientY - r.top - d / 2}px`;
    b.appendChild(s); setTimeout(() => s.remove(), 600);
  });

  // ---- tabs ----
  $$('[data-tabs]').forEach((box) => {
    const btns = $$('.tabs button', box), panels = $$('.panel', box);
    const show = (name) => {
      btns.forEach((b) => b.classList.toggle('on', b.dataset.tab === name));
      panels.forEach((p) => p.classList.toggle('on', p.dataset.panel === name));
      store.set('tab:' + location.pathname, name);
    };
    btns.forEach((b) => b.addEventListener('click', () => show(b.dataset.tab)));
    const saved = location.hash.slice(1) || store.get('tab:' + location.pathname);
    show(btns.some((b) => b.dataset.tab === saved) ? saved : btns[0].dataset.tab);
  });

  // ---- filter chips ----
  $$('[data-filter-group]').forEach((g) => {
    const chips = $$('.chip', g), items = $$(g.dataset.filterGroup);
    chips.forEach((c) => c.addEventListener('click', () => {
      chips.forEach((x) => x.classList.toggle('on', x === c));
      items.forEach((it) => { it.style.display = (c.dataset.f === 'all' || it.dataset.status === c.dataset.f) ? '' : 'none'; });
    }));
  });

  // ---- messages auto-dismiss ----
  $$('.msg').forEach((m) => setTimeout(() => { m.style.transition = 'opacity .5s'; m.style.opacity = 0; setTimeout(() => m.remove(), 500); }, 6000));

  // ---- sign-up: show the fields for the chosen role ----
  const roleRadios = $$('input[name=role]');
  if (roleRadios.length) {
    const sync = () => {
      const r = (roleRadios.find((x) => x.checked) || {}).value || 'student';
      $$('.group').forEach((g) => g.classList.toggle('show', g.dataset.role === r));
    };
    roleRadios.forEach((x) => x.addEventListener('change', sync)); sync();
  }

  // ---- attendance helpers ----
  const allP = $('#mark-all-present'), allA = $('#mark-all-absent');
  const setAll = (v) => $$('.att-row input[type=radio][value="' + v + '"]').forEach((r) => { r.checked = true; });
  if (allP) allP.addEventListener('click', () => setAll('1'));
  if (allA) allA.addEventListener('click', () => setAll('0'));
})();
