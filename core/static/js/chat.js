/* AI chat: floating assistant on every page + full-page chatbot. Needs internet (the AI lives on the server side). */
(function () {
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  function md(t) {
    const lines = esc(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>').split('\n');
    let out = '', list = false;
    for (const ln of lines) {
      const m = /^\s*[-*]\s+(.*)/.exec(ln);
      if (m) { if (!list) { out += '<ul>'; list = true; } out += '<li>' + m[1] + '</li>'; }
      else { if (list) { out += '</ul>'; list = false; } out += ln ? ln + '<br>' : ''; }
    }
    return out + (list ? '</ul>' : '');
  }
  const csrf = () => ((document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || '');
  const SUGGEST = {
    student: ['Summarize this', 'Explain with an example', 'Quiz me', 'What should I revise?'],
    teacher: ['Suggest a lesson outline', 'Write 5 quiz questions', 'Draft an assignment', 'Ideas to engage students'],
  };

  function build(root, cfg) {
    root.innerHTML = '<div class="chat"><div class="chat-log"></div><div class="suggest"></div>' +
      '<div class="doc-chip" hidden><span class="doc-name"></span><button type="button" class="doc-x" aria-label="Remove document">✕</button></div>' +
      '<form class="chat-form"><button type="button" class="btn attach" aria-label="Attach a document" title="Attach PDF, Word, PowerPoint or text">📎</button><input type="file" hidden accept=".pdf,.docx,.pptx,.txt,.md"><input type="text" maxlength="1500" placeholder="Ask anything..." autocomplete="off" required>' +
      '<button class="btn" type="submit" aria-label="Send">➤</button></form></div>';
    const log = root.querySelector('.chat-log'), form = root.querySelector('form'), input = form.querySelector('input[type=text]');
    const sug = root.querySelector('.suggest');
    const fileIn = root.querySelector('input[type=file]'), chip = root.querySelector('.doc-chip'), attach = root.querySelector('.attach');
    const scope = () => ({ offering_id: cfg.offering || null, lesson_id: cfg.lesson || null });
    const showDoc = (name) => { chip.hidden = !name; chip.querySelector('.doc-name').textContent = name ? '📄 ' + name : ''; };
    attach.addEventListener('click', () => {
      if (!navigator.onLine) { add('sys', '📴 You are offline. Documents can only be attached when you are online.'); return; }
      fileIn.click();
    });
    fileIn.addEventListener('change', async () => {
      const f = fileIn.files[0]; fileIn.value = ''; if (!f) return;
      const note = add('sys', 'Reading ' + f.name + '...');
      const fd = new FormData(); fd.append('file', f); fd.append('offering_id', cfg.offering || ''); fd.append('lesson_id', cfg.lesson || '');
      try {
        const r = await fetch('/ai/chat/upload/', { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrf() }, body: fd });
        const j = await r.json(); note.remove();
        if (r.ok) { showDoc(j.name); add('sys', '✅ Document attached. Ask me to summarize it, explain it or quiz you.'); }
        else add('sys', j.error || 'Could not attach the file.');
      } catch (e) { note.remove(); add('sys', 'Could not reach the server. Check your connection.'); }
    });
    chip.querySelector('.doc-x').addEventListener('click', async () => {
      try { await fetch('/ai/chat/document/clear/', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() }, body: JSON.stringify(scope()) }); } catch (e) {}
      showDoc(null);
    });
    const add = (role, text) => {
      const b = document.createElement('div'); b.className = 'bubble ' + role;
      b.innerHTML = role === 'user' ? esc(text) : md(text); log.appendChild(b); log.scrollTop = log.scrollHeight; return b;
    };
    (SUGGEST[cfg.mode] || SUGGEST.student).forEach((s) => {
      const c = document.createElement('button'); c.type = 'button'; c.className = 'chip'; c.textContent = s;
      c.addEventListener('click', () => send(s)); sug.appendChild(c);
    });
    async function send(text) {
      text = (text || '').trim(); if (!text) return;
      add('user', text); input.value = ''; sug.style.display = 'none';
      if (!navigator.onLine) { add('sys', '📴 You are offline. The AI assistant needs an internet connection.'); return; }
      const wait = add('assistant', '<span class="typing"><i></i><i></i><i></i></span>'); wait.innerHTML = '<span class="typing"><i></i><i></i><i></i></span>';
      try {
        const r = await fetch('/ai/chat/', { method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() },
          body: JSON.stringify({ message: text, offering_id: cfg.offering || null, lesson_id: cfg.lesson || null }) });
        const j = await r.json(); wait.remove();
        add(r.ok ? 'assistant' : 'sys', r.ok ? j.reply : (j.error || 'Something went wrong.'));
      } catch (e) { wait.remove(); add('sys', 'Could not reach the server. Check your connection.'); }
    }
    form.addEventListener('submit', (e) => { e.preventDefault(); send(input.value); });
    // history + welcome
    const q = new URLSearchParams({ offering_id: cfg.offering || '', lesson_id: cfg.lesson || '' });
    fetch('/ai/chat/history/?' + q, { credentials: 'same-origin' }).then((r) => r.json()).then((j) => {
      showDoc(j.document);
      if (j.messages && j.messages.length) { j.messages.forEach((m) => add(m.role, m.text)); sug.style.display = 'none'; }
      else add('assistant', cfg.welcome);
    }).catch(() => add('assistant', cfg.welcome));
    return { input };
  }

  document.addEventListener('DOMContentLoaded', () => {
    // Floating assistant
    const root = document.getElementById('chat-root');
    if (root) {
      const cfg = { offering: root.dataset.offering, lesson: root.dataset.lesson, mode: root.dataset.mode,
        welcome: root.dataset.mode === 'teacher' ? 'Hi! I can help you plan lessons, quizzes and assignments.' :
          (root.dataset.lesson ? "Hi! Ask me anything about this lesson. 📖" : "Hi! I'm your study assistant. How can I help?") };
      const fab = document.createElement('button'); fab.className = 'fab'; fab.setAttribute('aria-label', 'Open AI assistant');
      fab.innerHTML = '✨';  fab.style.fontSize = '1.5rem';
      const panel = document.createElement('div'); panel.className = 'chat-panel';
      panel.innerHTML = '<div class="chat-head"><span>✨ AI Assistant</span><span style="flex:1"></span><button class="icon-btn" style="width:30px;height:30px;background:rgba(255,255,255,.2);color:#fff;border:0" aria-label="Close">✕</button></div><div class="chat-body" style="flex:1;min-height:0"></div>';
      document.body.append(panel, fab);
      let ready = false;
      const toggle = () => { panel.classList.toggle('open'); if (panel.classList.contains('open') && !ready) { ready = true; build(panel.querySelector('.chat-body'), cfg); } };
      fab.addEventListener('click', toggle); panel.querySelector('.chat-head button').addEventListener('click', toggle);
    }
    // Full page chatbot
    const page = document.getElementById('chat-page');
    if (page) {
      const mode = page.dataset.mode; const sel = document.getElementById('chat-context');
      const start = () => build(page, { offering: sel && sel.value, mode,
        welcome: mode === 'teacher' ? 'Hi! Tell me what you are teaching and I will help.' : 'Hi! Pick a subject above and ask me about it. 🎓' });
      start(); if (sel) sel.addEventListener('change', start);
    }
  });
})();