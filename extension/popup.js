const DEFAULTS = { enabled: true, dblclick: true, hover: true, typing: true, explain: true };
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// ---- toggles ----
chrome.storage.sync.get(DEFAULTS, (s) => {
  for (const k of Object.keys(DEFAULTS)) {
    const box = $(k);
    box.checked = !!s[k];
    box.onchange = () => chrome.storage.sync.set({ [k]: box.checked });
  }
});

// ---- search ----
function lookup(word) {
  return new Promise((resolve) => chrome.runtime.sendMessage({ type: 'lookup', word, ctx: {}, record: true }, (r) => resolve(r || {})));
}
async function search(word) {
  word = word.trim();
  if (!word) return;
  $('q').value = word;
  const out = $('result');
  out.innerHTML = '<div class="res muted">Looking up…</div>';
  const r = await lookup(word);
  if (r.error || !r.best) {
    out.innerHTML = `<div class="res"><div class="w">${esc(word)}</div><div class="muted">No meaning found.</div></div>`;
    return;
  }
  out.innerHTML = `<div class="res">
    <span class="w">${esc(r.word)}</span><span class="ph">${esc(r.phonetic || '')}</span>${r.pos ? `<span class="tag">${esc(r.pos)}</span>` : ''}
    <div class="def">${esc(r.best.def)}</div>
    ${(r.others || []).slice(0, 2).map((o) => `<div class="muted" style="margin-top:5px">${o.pos ? `<b>${esc(o.pos)}</b> · ` : ''}${esc(o.def)}</div>`).join('')}
    ${(r.synonyms || []).length ? `<div class="chips">${r.synonyms.map((s) => `<button class="chip">${esc(s)}</button>`).join('')}</div>` : ''}
  </div>`;
  out.querySelectorAll('.chip').forEach((b) => { b.onclick = () => search(b.textContent); });
  loadRecent();
}
$('form').onsubmit = (e) => { e.preventDefault(); search($('q').value); };

// ---- recent words ----
function loadRecent() {
  chrome.storage.local.get({ history: [] }, ({ history }) => {
    if (!history.length) return;
    $('recent').innerHTML = history.slice(0, 18).map((h) => `<button class="chip" title="${esc(h.def)}">${esc(h.word)}</button>`).join('');
    $('recent').querySelectorAll('.chip').forEach((b) => { b.onclick = () => search(b.textContent); });
  });
}
loadRecent();

$('q').focus();
