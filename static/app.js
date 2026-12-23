// ---------- Hilfen ----------
const $ = (s, el = document) => el.querySelector(s);
const toast = (txt = '✓ Gespeichert', err = false) => {
  const t = $('#toast'); if (!t) return;
  t.textContent = txt; t.style.color = err ? '#d70015' : '';
  t.classList.add('show'); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove('show'), 2500);
};

// Auto-Submit (normaler Reload) für Elemente mit data-autosubmit
document.addEventListener('change', e => {
  if (e.target.matches('[data-autosubmit]')) e.target.form.submit();
});

// ---------- Autosave: Formulare mit data-autosave speichern im Hintergrund ----------
const timers = new WeakMap();
async function autosave(form) {
  if (!form.checkValidity()) return;
  try {
    const r = await fetch(form.action, { method: 'POST', body: new FormData(form), headers: { 'X-Autosave': '1' } });
    toast(r.ok ? '✓ Gespeichert' : 'Speichern fehlgeschlagen', !r.ok);
  } catch { toast('Speichern fehlgeschlagen', true); }
}
function schedule(form, ms) {
  clearTimeout(timers.get(form));
  timers.set(form, setTimeout(() => autosave(form), ms));
}
document.addEventListener('input', e => {
  const f = e.target.form; if (f && f.hasAttribute('data-autosave')) schedule(f, 800);
});
document.addEventListener('change', e => {
  const f = e.target.form; if (f && f.hasAttribute('data-autosave')) schedule(f, 50);
});
document.addEventListener('submit', e => {
  const sub = e.submitter;
  const msg = (sub && sub.dataset.confirm) || e.target.dataset.confirm;
  if (msg && !confirm(msg)) { e.preventDefault(); return; }
  if (e.target.hasAttribute('data-autosave') && !(sub && sub.name === 'aktion')) {
    e.preventDefault(); schedule(e.target, 0);
    document.activeElement?.blur?.();
  }
});

// ---------- Programmfenster: Druckansichten & Dateien in der App öffnen ----------
document.addEventListener('click', async e => {
  if (!('desktop' in document.documentElement.dataset) || e.defaultPrevented) return;
  const a = e.target.closest('a[target="_blank"]');
  if (!a || a.origin !== location.origin) return;   // fremde Seiten öffnen weiter im Browser
  e.preventDefault();
  const r = await fetch('/fenster/neu', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pfad: a.pathname + a.search }) });
  const j = await r.json();
  if (j.download) location.href = j.download;
});

// ---------- Textareas wachsen mit ----------
const grow = ta => { ta.style.height = 'auto'; ta.style.height = (ta.scrollHeight + 2) + 'px'; };
document.querySelectorAll('textarea.autosize').forEach(ta => { grow(ta); ta.addEventListener('input', () => grow(ta)); });

// ---------- Auf-/Zuklappen ----------
function setOpen(panel, open) {
  panel.hidden = !open;
  document.querySelectorAll(`[data-toggle="#${panel.id}"]`).forEach(btn => {
    btn.setAttribute('aria-expanded', open);
    if (btn.classList.contains('toggle')) btn.classList.toggle('open', open);
  });
}
document.addEventListener('click', e => {
  const t = e.target.closest('[data-toggle]');
  if (t) { e.preventDefault(); const p = $(t.dataset.toggle); setOpen(p, p.hidden); return; }
  const o = e.target.closest('[data-open]');
  if (o) {
    e.preventDefault(); o.dataset.open.split(',').forEach(sel => setOpen($(sel), true));
    o.closest('details')?.removeAttribute('open');
    const f = o.dataset.focus && $(o.dataset.focus);
    if (f) { f.scrollIntoView({ behavior: 'smooth', block: 'center' }); f.querySelector('input')?.focus(); }
  }
});
// Ganze Anbieterzeile aufklappen (außer bei Klick auf Bedienelemente)
document.addEventListener('click', e => {
  const row = e.target.closest('.rowclick');
  if (!row || e.target.closest('a,button,select,input,summary,details,form,label')) return;
  const p = $(row.dataset.row); setOpen(p, p.hidden);
});
// Anker #t123 -> Details dieses Anbieters öffnen
if (location.hash.startsWith('#t')) {
  const d = $('#d' + location.hash.slice(2)); if (d) setOpen(d, true);
}

// Menüs schließen bei Klick außerhalb
document.addEventListener('click', e => {
  document.querySelectorAll('details.menu[open]').forEach(d => { if (!d.contains(e.target)) d.removeAttribute('open'); });
});

// ---------- Anschreiben ----------
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-copy]'); if (!b) return;
  const el = $(b.dataset.copy); const txt = el.value ?? el.textContent;
  try { await navigator.clipboard.writeText(txt); } catch { el.select?.(); document.execCommand('copy'); }
  toast('✓ In Zwischenablage kopiert');
});
document.addEventListener('click', e => {
  const b = e.target.closest('[data-mailto]'); if (!b) return;
  const to = $('#an')?.value || b.dataset.mailto;
  const subj = $('#betreff').value, body = $('#text').value;
  if (body.length > 1800 && !confirm('Der Text ist lang – manche Mailprogramme kürzen ihn. Tipp: „Text kopieren“ und einfügen. Trotzdem öffnen?')) return;
  location.href = `mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent(subj)}&body=${encodeURIComponent(body)}`;
});

// Platzhalter in Vorlagen-Editor einfügen
document.addEventListener('click', e => {
  const c = e.target.closest('.ph code'); if (!c) return;
  const ta = $('#inhalt'); const s = ta.selectionStart, t = c.textContent;
  ta.value = ta.value.slice(0, s) + t + ta.value.slice(ta.selectionEnd);
  ta.focus(); ta.selectionStart = ta.selectionEnd = s + t.length;
});

// ---------- Anforderungsprüfung: Klick wechselt den Wert ----------
const ERF = ['', 'ja', 'teilweise', 'nein'];
const ERF_SYM = { '': '·', ja: '✓', teilweise: '½', nein: '✕' };
document.addEventListener('click', async e => {
  const b = e.target.closest('.erf-btn'); if (!b) return;
  const neu = ERF[(ERF.indexOf(b.dataset.w) + 1) % ERF.length];
  const alt = b.dataset.w;
  const ERF_TXT = { '': 'nicht geprüft', ja: 'erfüllt', teilweise: 'teilweise erfüllt', nein: 'nicht erfüllt' };
  b.dataset.w = neu; b.className = 'erf-btn e-' + (neu || 'offen'); b.textContent = ERF_SYM[neu];
  b.setAttribute('aria-label', `${b.dataset.label}: ${ERF_TXT[neu]}`);
  try {
    const r = await fetch('/erfuellung', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ anforderung_id: +b.dataset.a, teilnahme_id: +b.dataset.t, wert: neu }) });
    if (!r.ok) throw 0;
    const s = (await r.json()).summe, cell = document.getElementById('es' + b.dataset.t);
    if (cell) cell.innerHTML = `<b>${s.grad == null ? '–' : s.grad + ' %'}</b><div class="small muted">Muss ${s.muss_ok}/${s.muss_n}</div>` +
      (s.ausschluss ? '<div class="pill" style="background:var(--red-bg);color:var(--red);margin-top:4px">Muss verfehlt</div>'
                    : (s.offen ? `<div class="small faint">${s.offen} offen</div>` : ''));
    toast();
  } catch { b.dataset.w = alt; b.className = 'erf-btn e-' + (alt || 'offen'); b.textContent = ERF_SYM[alt]; toast('Speichern fehlgeschlagen', true); }
});
