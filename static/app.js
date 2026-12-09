// Auto-Submit für Selects/Inputs mit data-autosubmit
document.addEventListener('change', e => {
  if (e.target.matches('[data-autosubmit]')) e.target.form.submit();
});

// Bestätigung vor Löschaktionen
document.addEventListener('submit', e => {
  const msg = e.submitter && e.submitter.dataset.confirm || e.target.dataset.confirm;
  if (msg && !confirm(msg)) e.preventDefault();
});

// Menüs (details.menu) schließen bei Klick außerhalb
document.addEventListener('click', e => {
  document.querySelectorAll('details.menu[open]').forEach(d => { if (!d.contains(e.target)) d.removeAttribute('open'); });
});

// Kanban Drag & Drop
(function () {
  let dragged = null;
  document.querySelectorAll('.card[draggable]').forEach(c => {
    c.addEventListener('dragstart', e => { dragged = c; c.classList.add('dragging'); e.dataTransfer.effectAllowed = 'move'; });
    c.addEventListener('dragend', () => { c.classList.remove('dragging'); dragged = null; });
  });
  document.querySelectorAll('.col[data-status]').forEach(col => {
    col.addEventListener('dragover', e => { e.preventDefault(); col.classList.add('over'); });
    col.addEventListener('dragleave', () => col.classList.remove('over'));
    col.addEventListener('drop', async e => {
      e.preventDefault(); col.classList.remove('over');
      if (!dragged) return;
      const from = dragged.closest('.col');
      if (from === col) return;
      const card = dragged;
      const res = await fetch(`/vorgang/${card.dataset.id}/status`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: col.dataset.status })
      });
      if (!res.ok) return alert('Status konnte nicht geändert werden.');
      col.querySelector('.empty')?.remove();
      col.querySelector('.cards').appendChild(card);
      [from, col].forEach(c => c.querySelector('.n').textContent = c.querySelectorAll('.card').length);
    });
  });
})();

// Kopieren-Buttons: data-copy="#selector"
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-copy]');
  if (!b) return;
  const el = document.querySelector(b.dataset.copy);
  const txt = el.value ?? el.textContent;
  try { await navigator.clipboard.writeText(txt); }
  catch { el.select?.(); document.execCommand('copy'); }
  const old = b.textContent; b.textContent = '✓ Kopiert'; setTimeout(() => b.textContent = old, 1400);
});

// E-Mail öffnen aus Anschreiben
document.addEventListener('click', e => {
  const b = e.target.closest('[data-mailto]');
  if (!b) return;
  const to = b.dataset.mailto;
  const subj = document.querySelector('#betreff').value;
  const body = document.querySelector('#text').value;
  if (body.length > 1800 && !confirm('Der Text ist lang – manche Mailprogramme kürzen ihn beim Öffnen. Tipp: „Text kopieren“ und einfügen. Trotzdem öffnen?')) return;
  location.href = `mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent(subj)}&body=${encodeURIComponent(body)}`;
});

// Platzhalter in Vorlagen-Editor einfügen
document.addEventListener('click', e => {
  const c = e.target.closest('.ph code');
  if (!c) return;
  const ta = document.querySelector('#inhalt');
  const s = ta.selectionStart, t = c.textContent;
  ta.value = ta.value.slice(0, s) + t + ta.value.slice(ta.selectionEnd);
  ta.focus(); ta.selectionStart = ta.selectionEnd = s + t.length;
});
