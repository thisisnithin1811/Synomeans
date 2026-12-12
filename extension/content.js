// Synomeans — runs on every page.
//  • Double-click a word (or point at it and tap Ctrl) -> meaning in this sentence + synonyms
//  • Select a sentence -> "Explain words" -> meaning of every harder word in it
//  • Typing in any text box -> a small badge suggests synonyms; click one to swap it in
(() => {
  if (window.__synomeansLoaded) return;
  window.__synomeansLoaded = true;

  // ---------------- settings ----------------
  const DEFAULTS = { enabled: true, dblclick: true, hover: true, typing: true, explain: true };
  let S = { ...DEFAULTS };
  try {
    chrome.storage.sync.get(DEFAULTS, (v) => { S = { ...DEFAULTS, ...v }; refreshTyping(); });
    chrome.storage.onChanged.addListener((ch, area) => {
      if (area !== 'sync') return;
      for (const k in ch) S[k] = ch[k].newValue;
      if (!S.enabled) { closeCard(); hideExplainBtn(); }
      refreshTyping();
    });
  } catch (_) { /* extension reloaded */ }

  // Everyday words that never need explaining.
  const COMMON = new Set(`a about above across act add after again against age ago agree all almost alone along already also
although always am among an and another answer any anyone anything appear are area around as ask at away back bad be
became because become been before began begin behind being believe below best better between big bit black blue body
book both boy bring brother brought build business but buy by call came can car care carry case cat cause certain change
child children city class clear close cold come common company could country course cut dark day did different do does
dog done door down draw during each early earth eat end enough even ever every eye face fact fall family far fast father
feel feet few field find fine fire first fish five food foot for form found four friend from front full game gave get girl
give go good got great green group grow had half hand happen happy hard has have he head hear heard help her here high him
his hold home hope horse hot hour house how however i idea if important in inside into is it its job just keep kind king
knew know land large last late later learn leave left less let letter life light like line list little live long look lot
love low made make man many may me mean men might mind minute miss money more morning most mother move much must my name
near need never new next nice night no not nothing now number of off often oh old on once one only open or order other our
out over own page paper part pass people perhaps person picture place plan play please point possible power problem
pull put question quick quite rain ran read ready real really red remember rest right river road room round run said same
saw say school sea second see seem seen sell send sentence set several shall she ship short should show side simple since
sing sit six size sleep slow small so some someone something sometimes song soon sound speak stand start state stay still
stop story street strong study such sun sure table take talk tell ten than thank that the their them then there these they
thing think this those though thought three through time to today together told too took top toward town tree true try
turn two under understand until up upon us use used very voice wait walk want war warm was watch water way we week well
went were what when where which while white who whole why will wind with without woman women word work world would write
year yes yet you young your yours am pm ok okay hello hi thanks also etc via per got gets getting going went goes doing
done made makes making said says saying took takes taking came comes coming gave gives giving looked looks looking used
uses using wanted wants felt feels thinking thought told tells asked asks worked works called calls tried tries put puts
let lets kept keeps seemed seems left leaves began begins showed shows heard hears played plays ran runs moved moves lived
lives believed brought happened wrote writes sat stood lost paid met included continued set learned changed led understood
watched followed stopped created spoke read allowed added spent grew opened walked won offered remembered loved considered
appeared bought waited served died sent expected built stayed fell cut reached killed remained suggested raised passed sold
required reported decided pulled things people years days times ways words men women children friends parents students
everyone everything nobody somebody anybody maybe yeah sorry please thank thanks good bad great new old first last long
little own other right big high different small large next early young important few public same able`.split(/\s+/));

  const WORD_RE = /[A-Za-z][A-Za-z'’-]*[A-Za-z]|[A-Za-z]/g;
  const isWordChar = (c) => !!c && /[A-Za-z'’-]/.test(c);

  function baseOf(w) {
    const l = w.toLowerCase().replace(/[’']s$/, '');
    return [l, l.replace(/s$/, ''), l.replace(/es$/, ''), l.replace(/ed$/, ''), l.replace(/d$/, ''), l.replace(/ing$/, ''),
      l.replace(/ing$/, 'e'), l.replace(/ly$/, ''), l.replace(/ies$/, 'y'), l.replace(/ied$/, 'y')];
  }
  const RARE_MAX = 30; // words used more than 30x per million are everyday words
  const isEveryday = (res) => res && res.freq != null && res.freq > RARE_MAX;
  function isInteresting(w) {
    if (!w || w.length < 3 || w.length > 30) return false;
    if (/^[A-Z]{2,}$/.test(w)) return false; // acronyms
    return !baseOf(w).some((b) => COMMON.has(b));
  }

  // ---------------- UI shell (shadow DOM so page styles can't break it) ----------------
  const CSS = `
:host { all: initial; }
* { box-sizing: border-box; }
.wrap, .wrap * { font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, "Helvetica Neue", Arial, sans-serif; }
.card {
  position: fixed; width: 340px; max-width: calc(100vw - 16px); max-height: min(440px, calc(100vh - 16px)); overflow: auto;
  background: #fff; color: #1f2937; border: 1px solid #e5e7eb; border-radius: 14px;
  box-shadow: 0 16px 40px rgba(15, 23, 42, .18), 0 2px 6px rgba(15, 23, 42, .08);
  padding: 14px 16px 12px; font-size: 14px; line-height: 1.45; animation: pop .12s ease-out; pointer-events: auto;
}
.card.wide { width: 400px; }
@keyframes pop { from { opacity: 0; transform: translateY(4px) scale(.98); } to { opacity: 1; transform: none; } }
.hd { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.w { font-size: 20px; font-weight: 700; color: #0f172a; letter-spacing: -.01em; word-break: break-word; }
.w.sm { font-size: 15px; }
.ph { color: #64748b; font-size: 13px; }
.sp { flex: 1; }
.ic { all: unset; cursor: pointer; width: 26px; height: 26px; border-radius: 8px; display: inline-flex; align-items: center; justify-content: center; color: #64748b; flex: none; }
.ic:hover { background: #f1f5f9; color: #0f172a; }
.ic svg { width: 16px; height: 16px; }
.tag { display: inline-block; font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .05em; color: #0f766e; background: #ccfbf1; border-radius: 6px; padding: 1px 7px; }
.label { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .06em; color: #94a3b8; margin: 12px 0 6px; }
.best { background: #f0fdfa; border-left: 3px solid #14b8a6; border-radius: 8px; padding: 8px 10px; color: #134e4a; font-size: 14.5px; }
.ex { color: #475569; font-style: italic; font-size: 13px; margin-top: 6px; }
.sent { color: #64748b; font-size: 12.5px; margin-top: 8px; line-height: 1.5; }
.sent mark { background: #fef08a; color: #0f172a; border-radius: 3px; padding: 0 2px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip { all: unset; cursor: pointer; font-size: 13px; padding: 3px 10px; border-radius: 999px; background: #f0fdfa; color: #115e59; border: 1px solid #99f6e4; transition: background .1s; }
.chip:hover { background: #14b8a6; border-color: #14b8a6; color: #fff; }
.muted { color: #94a3b8; font-size: 12.5px; }
.hint { color: #94a3b8; font-size: 11.5px; font-weight: 400; text-transform: none; letter-spacing: 0; margin-left: 4px; }
details { margin-top: 10px; }
summary { cursor: pointer; color: #0f766e; font-size: 13px; font-weight: 600; list-style: none; }
summary::-webkit-details-marker { display: none; }
summary::before { content: '▸ '; }
details[open] summary::before { content: '▾ '; }
ol { margin: 6px 0 0; padding-left: 20px; color: #334155; font-size: 13px; }
ol li { margin: 3px 0; }
ol .p { color: #0f766e; font-size: 11px; font-weight: 600; margin-right: 4px; }
.skel { height: 12px; border-radius: 6px; background: linear-gradient(90deg, #f1f5f9, #e2e8f0, #f1f5f9); background-size: 200% 100%; animation: sh 1s linear infinite; margin: 8px 0; }
@keyframes sh { to { background-position: -200% 0; } }
a.lnk { color: #0f766e; font-weight: 600; text-decoration: none; }
a.lnk:hover { text-decoration: underline; }
.row { padding: 9px 0; border-top: 1px solid #f1f5f9; }
.row:first-child { border-top: 0; }
.rw { display: flex; align-items: center; gap: 6px; margin-bottom: 2px; }
.rw b { cursor: pointer; color: #0f172a; font-size: 14.5px; }
.rw b:hover { color: #0f766e; text-decoration: underline; }
.rd { color: #334155; font-size: 13.5px; margin-bottom: 5px; }
.row .chip { font-size: 12px; padding: 2px 8px; }
.foot { margin-top: 10px; font-size: 11.5px; color: #94a3b8; }
.explain { position: fixed; pointer-events: auto; all: unset; cursor: pointer; position: fixed; display: inline-flex; align-items: center; gap: 6px;
  background: #0f766e; color: #fff; font-size: 12.5px; font-weight: 600; padding: 5px 11px; border-radius: 999px;
  box-shadow: 0 6px 18px rgba(15, 118, 110, .35); animation: pop .12s ease-out; }
.explain:hover { background: #115e59; }
.explain svg { width: 14px; height: 14px; }
.badge { all: unset; position: fixed; pointer-events: auto; cursor: pointer; width: 26px; height: 26px; border-radius: 50%;
  background: #0f766e; color: #fff; display: flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700;
  box-shadow: 0 3px 10px rgba(15, 23, 42, .25); transition: transform .12s; }
.badge:hover { transform: scale(1.1); }
.badge.idle { background: #94a3b8; }
.badge svg { width: 14px; height: 14px; }
.badge .n { position: absolute; top: -5px; right: -6px; min-width: 16px; height: 16px; padding: 0 4px; border-radius: 8px; background: #f59e0b; color: #fff; font-size: 10px; line-height: 16px; text-align: center; }
.pill { position: fixed; pointer-events: auto; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; max-width: 420px;
  background: #fff; color: #1f2937; border: 1px solid #e5e7eb; border-radius: 12px; padding: 6px 8px 6px 10px; font-size: 13px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, .16); animation: pop .12s ease-out; }
.pill b { cursor: pointer; color: #0f172a; }
.pill b:hover { color: #0f766e; text-decoration: underline; }
.pill .d { color: #64748b; font-size: 12.5px; max-width: 220px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.pill .chip { font-size: 12px; padding: 2px 8px; }
@media (prefers-color-scheme: dark) {
  .card, .pill { background: #1e293b; color: #e2e8f0; border-color: #334155; }
  .w, .rw b, .pill b { color: #f8fafc; }
  .best { background: #134e4a; color: #ccfbf1; }
  .ex, .rd { color: #cbd5e1; }
  .sent, .pill .d { color: #94a3b8; }
  .sent mark { background: #854d0e; color: #fef9c3; }
  .chip { background: #134e4a; color: #ccfbf1; border-color: #0f766e; }
  .ic:hover { background: #334155; color: #f8fafc; }
  .row { border-color: #334155; }
  ol { color: #cbd5e1; }
  .skel { background: linear-gradient(90deg, #334155, #475569, #334155); background-size: 200% 100%; }
}`;

  const ICON = {
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    speak: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5L6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 010 7M19 5a10 10 0 010 14"/></svg>',
    back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>',
    book: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 016.5 17H20V3H6.5A2.5 2.5 0 004 5.5v14z"/><path d="M4 19.5A2.5 2.5 0 006.5 22H20v-5"/></svg>',
  };

  const host = document.createElement('synomeans-ui');
  host.style.cssText = 'all:initial;position:fixed;top:0;left:0;width:0;height:0;z-index:2147483647;';
  const shadow = host.attachShadow({ mode: 'open' });
  shadow.innerHTML = `<style>${CSS}</style><div class="wrap" id="layer"></div>`;
  const layer = shadow.getElementById('layer');
  const mount = () => { if (!host.isConnected) (document.body || document.documentElement).appendChild(host); };
  // Clicking our UI must not steal focus from the text box being edited.
  host.addEventListener('mousedown', (e) => {
    const t = e.composedPath()[0];
    if (field && !(t && t.tagName === 'SUMMARY')) e.preventDefault();
  });
  const inUI = (e) => e.composedPath().includes(host);

  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const el = (html) => { const t = document.createElement('template'); t.innerHTML = html.trim(); return t.content.firstElementChild; };

  // ---------------- talking to the background ----------------
  function lookup(word, ctx, opts = {}) {
    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage({ type: 'lookup', word, ctx, record: !!opts.record }, (res) => {
          if (chrome.runtime.lastError) resolve({ error: chrome.runtime.lastError.message });
          else resolve(res || { error: 'No response' });
        });
      } catch (_) {
        resolve({ error: 'Synomeans was updated — please refresh this page.' });
      }
    });
  }

  // ---------------- sentence / context helpers ----------------
  function sentenceAround(text, offset) {
    const LIM = 600;
    offset = Math.max(0, Math.min(offset, text.length));
    let s = offset;
    let e = offset;
    const minS = Math.max(0, offset - LIM);
    const maxE = Math.min(text.length, offset + LIM);
    while (s > minS) {
      const c = text[s - 1];
      if (c === '\n') break;
      if (/\s/.test(c) && /[.!?]/.test(text[s - 2] || '')) break;
      s--;
    }
    while (e < maxE) {
      const c = text[e];
      if (c === '\n') break;
      if (/[.!?]/.test(c) && (e + 1 >= text.length || /\s/.test(text[e + 1]))) { e++; break; }
      e++;
    }
    while (s < e && /\s/.test(text[s])) s++;
    return { sentence: text.slice(s, e), start: s };
  }

  function ctxFor(sentence, localIdx) {
    const words = [...sentence.matchAll(WORD_RE)];
    let i = words.findIndex((m) => localIdx >= m.index && localIdx < m.index + m[0].length);
    if (i < 0) i = words.findIndex((m) => m.index >= localIdx);
    const trimmed = sentence.replace(/\s+/g, ' ').trim().slice(0, 400);
    if (i < 0) return { sentence: trimmed };
    return {
      sentence: trimmed,
      left: words[i - 1] ? words[i - 1][0] : '',
      right: words[i + 1] ? words[i + 1][0] : '',
    };
  }

  const BLOCK_SEL = 'p,li,td,th,dd,dt,blockquote,h1,h2,h3,h4,h5,h6,pre,figcaption,caption,label,summary,article,section,main,div,body';
  function ctxFromRange(range) {
    try {
      const n = range.startContainer;
      const e = n.nodeType === 1 ? n : n.parentElement;
      const block = (e && e.closest(BLOCK_SEL)) || document.body;
      const pre = document.createRange();
      pre.selectNodeContents(block);
      pre.setEnd(range.startContainer, range.startOffset);
      const off = pre.toString().length;
      const text = block.textContent || '';
      const { sentence, start } = sentenceAround(text, off);
      return ctxFor(sentence, off - start);
    } catch (_) {
      return { sentence: '' };
    }
  }

  function trimSpan(text, s, e) {
    while (s < e && !/[A-Za-z]/.test(text[s])) s++;
    while (e > s && !/[A-Za-z]/.test(text[e - 1])) e--;
    return [s, e];
  }
  const isSingleWord = (w) => /^[A-Za-z][A-Za-z'’-]{0,40}$/.test(w);

  // ---------------- editable fields ----------------
  function editableRoot(t) {
    if (!t || t.nodeType !== 1) return null;
    if (t.tagName === 'TEXTAREA') return t;
    if (t.tagName === 'INPUT') {
      const ty = (t.getAttribute('type') || 'text').toLowerCase();
      return ty === 'text' || ty === 'search' ? t : null;
    }
    if (t.isContentEditable) {
      let r = t;
      while (r.parentElement && r.parentElement.isContentEditable) r = r.parentElement;
      return r;
    }
    return null;
  }
  const isPlainField = (f) => f && (f.tagName === 'TEXTAREA' || f.tagName === 'INPUT');

  const BLOCK_TAGS = /^(P|DIV|LI|UL|OL|H[1-6]|BLOCKQUOTE|PRE|TR|TD|TH|TABLE|SECTION|ARTICLE|HEADER|FOOTER)$/;
  function blockOf(node, root) {
    let e = node.parentElement;
    while (e && e !== root && !BLOCK_TAGS.test(e.tagName)) e = e.parentElement;
    return e || root;
  }
  // Text of a rich editor, with a "\n" between paragraphs, plus a map back to DOM text nodes.
  function flatten(root) {
    const map = [];
    let text = '';
    let lastBlock = null;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let n;
    while ((n = w.nextNode())) {
      if (n.nodeType === 1) {
        if (n.tagName === 'BR') text += '\n';
        continue;
      }
      const b = blockOf(n, root);
      if (lastBlock && b !== lastBlock && !text.endsWith('\n')) text += '\n';
      lastBlock = b;
      map.push({ node: n, start: text.length });
      text += n.data;
    }
    return { text, map };
  }
  function domToIndex(f, node, off) {
    if (node.nodeType === 3) {
      const m = f.map.find((x) => x.node === node);
      if (m) return m.start + Math.min(off, node.data.length);
    }
    try {
      const r = document.createRange();
      r.setStart(node, off);
      for (const m of f.map) if (r.comparePoint(m.node, 0) >= 0) return m.start;
    } catch (_) { /* ignore */ }
    return f.text.length;
  }
  function indexToDom(f, idx) {
    let best = f.map[0];
    for (const m of f.map) { if (m.start <= idx) best = m; else break; }
    if (!best) return null;
    return { node: best.node, offset: Math.min(idx - best.start, best.node.data.length) };
  }
  function nearestIndexOf(text, word, around) {
    let best = -1;
    let bd = Infinity;
    let i = text.indexOf(word);
    while (i >= 0) {
      const d = Math.abs(i - around);
      if (d < bd) { bd = d; best = i; }
      i = text.indexOf(word, i + 1);
    }
    return best;
  }

  function fieldState(f) {
    if (isPlainField(f)) return { text: f.value || '', caret: f.selectionEnd == null ? (f.value || '').length : f.selectionEnd };
    const fl = flatten(f);
    const sel = (f.getRootNode && f.getRootNode().getSelection ? f.getRootNode() : document).getSelection();
    let caret = fl.text.length;
    if (sel && sel.rangeCount && f.contains(sel.focusNode)) caret = domToIndex(fl, sel.focusNode, sel.focusOffset);
    return { text: fl.text, caret };
  }

  // Swap a word inside a text box / rich editor (keeps undo working where possible).
  function replaceWord(target, newWord) {
    const { word } = target;
    const caretBefore = fieldState(target.el).caret;
    const caretAfter = (s, e) => (caretBefore >= e ? caretBefore + newWord.length - word.length : caretBefore <= s ? caretBefore : s + newWord.length);
    if (isPlainField(target.el)) {
      const f = target.el;
      let s = target.start;
      if ((f.value || '').slice(s, s + word.length) !== word) s = nearestIndexOf(f.value || '', word, s);
      if (s < 0) return false;
      const e = s + word.length;
      const restore = () => { const c = caretAfter(s, e); f.setSelectionRange(c, c); };
      f.focus();
      f.setSelectionRange(s, e);
      let ok = false;
      try { ok = document.execCommand('insertText', false, newWord); } catch (_) { ok = false; }
      if (!ok || f.value.slice(s, s + newWord.length) !== newWord) {
        f.setRangeText(newWord, s, e, 'end');
        f.dispatchEvent(new Event('input', { bubbles: true }));
      }
      restore();
      return true;
    }
    const root = target.el;
    const fl = flatten(root);
    let s = target.start;
    if (fl.text.slice(s, s + word.length) !== word) s = nearestIndexOf(fl.text, word, s);
    if (s < 0) return false;
    const a = indexToDom(fl, s);
    const b = indexToDom(fl, s + word.length);
    if (!a || !b) return false;
    const r = document.createRange();
    r.setStart(a.node, a.offset);
    r.setEnd(b.node, b.offset);
    root.focus();
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(r);
    let ok = false;
    try { ok = document.execCommand('insertText', false, newWord); } catch (_) { ok = false; }
    if (!ok) { r.deleteContents(); r.insertNode(document.createTextNode(newWord)); root.dispatchEvent(new Event('input', { bubbles: true })); }
    // put the cursor back where the person was typing
    try {
      const fl2 = flatten(root);
      const p = indexToDom(fl2, caretAfter(s, s + word.length));
      if (p) { const c = document.createRange(); c.setStart(p.node, p.offset); c.collapse(true); sel.removeAllRanges(); sel.addRange(c); }
    } catch (_) { /* ignore */ }
    return true;
  }

  // Put a synonym in the same form as the original ("running" + sprint -> "sprinting").
  function inflectLike(orig, lemma, syn) {
    let out = syn;
    const o = orig.toLowerCase();
    const l = (lemma || o).toLowerCase();
    // stun -> stunned, stop -> stopping (short consonant-vowel-consonant words double the last letter)
    const dbl = (w) => (/^[^aeiou]*[aeiou][bdgklmnprt]$/.test(w) ? w + w.slice(-1) : w);
    if (o !== l && !syn.includes(' ')) {
      if (/ing$/.test(o) && !/ing$/.test(syn)) out = /[^e]e$/.test(syn) ? syn.slice(0, -1) + 'ing' : dbl(syn) + 'ing';
      else if (/ed$/.test(o) && !/ed$/.test(syn)) out = /e$/.test(syn) ? syn + 'd' : /[^aeiou]y$/.test(syn) ? syn.slice(0, -1) + 'ied' : dbl(syn) + 'ed';
      else if (/s$/.test(o) && !/s$/.test(syn)) out = /(s|sh|ch|x|z)$/.test(syn) ? syn + 'es' : /[^aeiou]y$/.test(syn) ? syn.slice(0, -1) + 'ies' : syn + 's';
    }
    if (/^[A-Z]/.test(orig)) out = out[0].toUpperCase() + out.slice(1);
    if (/^[A-Z]+$/.test(orig) && orig.length > 1) out = out.toUpperCase();
    return out;
  }

  // ---------------- the word card ----------------
  let card = null;
  let cardRect = null;
  let token = 0;
  let stack = []; // render functions for the Back button

  function place(node, rect) {
    const w = node.offsetWidth;
    const h = node.offsetHeight;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const gap = 8;
    const x = Math.min(Math.max(8, rect.left), vw - w - 8);
    let y = rect.bottom + gap;
    if (y + h > vh - 8) y = rect.top - gap - h >= 8 ? rect.top - gap - h : Math.max(8, vh - h - 8);
    node.style.left = `${Math.max(8, x)}px`;
    node.style.top = `${y}px`;
  }

  function openCard(rect, wide) {
    mount();
    if (!card) {
      card = el('<div class="card" role="dialog" aria-label="Word meaning"></div>');
      layer.appendChild(card);
    }
    card.classList.toggle('wide', !!wide);
    cardRect = rect;
    return card;
  }
  function closeCard() {
    if (card) card.remove();
    card = null;
    stack = [];
    token++;
  }
  const relayout = () => { if (card && cardRect) place(card, cardRect); };

  function header(title, opts = {}) {
    return `<div class="hd">
      ${stack.length ? `<button class="ic back" title="Back">${ICON.back}</button>` : ''}
      <div class="w ${opts.small ? 'sm' : ''}">${esc(title)}</div>
      ${opts.phonetic ? `<span class="ph">${esc(opts.phonetic)}</span>` : ''}
      ${opts.speak ? `<button class="ic say" title="Pronounce">${ICON.speak}</button>` : ''}
      <span class="sp"></span>
      <button class="ic x" title="Close (Esc)">${ICON.close}</button>
    </div>`;
  }
  function wireHeader(c, word) {
    const x = c.querySelector('.x');
    if (x) x.onclick = closeCard;
    const b = c.querySelector('.back');
    if (b) b.onclick = () => { const fn = stack.pop(); if (fn) fn(); };
    const s = c.querySelector('.say');
    if (s) s.onclick = () => speak(word);
  }
  function speak(word) {
    try {
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(word);
      u.lang = 'en-US';
      u.rate = 0.9;
      speechSynthesis.speak(u);
    } catch (_) { /* no speech */ }
  }
  function highlight(sentence, word) {
    if (!sentence) return '';
    const s = sentence.length > 220 ? `${sentence.slice(0, 220)}…` : sentence;
    const re = new RegExp(`\\b(${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})\\b`, 'i');
    return esc(s).replace(re, '<mark>$1</mark>');
  }

  // Shows the card for one word. `target` = where to put a synonym if the word is in a text box.
  async function showWordCard(word, ctx, rect, target, fromStack) {
    if (!fromStack) stack = [];
    const c = openCard(rect, false);
    const my = ++token;
    c.innerHTML = `${header(word, { speak: true })}<div class="skel" style="width:85%"></div><div class="skel" style="width:60%"></div><div class="skel" style="width:70%"></div>`;
    wireHeader(c, word);
    place(c, rect);
    const res = await lookup(word, ctx, { record: true });
    if (my !== token) return;
    renderWord(c, word, ctx, rect, target, res);
  }

  function renderWord(c, word, ctx, rect, target, res) {
    if (res.error || res.notFound || !res.best) {
      const syn = (res.synonyms || []);
      c.innerHTML = `${header(word, { speak: true })}
        <div class="muted">${res.error ? esc(res.error) : `No dictionary meaning found for “${esc(word)}”.`}</div>
        ${syn.length ? `<div class="label">Similar words</div><div class="chips">${syn.map((s) => `<button class="chip" data-w="${esc(s)}">${esc(s)}</button>`).join('')}</div>` : ''}
        <div class="foot"><a class="lnk" target="_blank" rel="noopener" href="https://www.google.com/search?q=${encodeURIComponent(`define ${word}`)}">Search the web →</a></div>`;
    } else {
      const canReplace = !!target;
      const syns = (res.synonyms || []).map((s) => (canReplace ? inflectLike(word, res.lemma, s) : s));
      const base = res.baseForm || res.lemma;
      c.innerHTML = `${header(word, { speak: true, phonetic: res.phonetic })}
        <div>${res.pos ? `<span class="tag">${esc(res.pos)}</span>` : ''}
          ${base && base !== word.toLowerCase() ? ` <span class="muted">from “${esc(base)}”</span>` : ''}</div>
        <div class="label">${ctx && ctx.sentence ? 'Meaning in this sentence' : 'Meaning'}</div>
        <div class="best">${esc(res.best.def)}</div>
        ${res.best.example ? `<div class="ex">“${esc(res.best.example)}”</div>` : ''}
        ${ctx && ctx.sentence ? `<div class="sent">${highlight(ctx.sentence, word)}</div>` : ''}
        ${syns.length ? `<div class="label">Synonyms <span class="hint">${canReplace ? 'click to replace' : 'click to see meaning'}</span></div>
          <div class="chips">${syns.map((s) => `<button class="chip" data-w="${esc(s)}">${esc(s)}</button>`).join('')}</div>` : ''}
        ${(res.others || []).length ? `<details><summary>Other meanings (${res.others.length})</summary><ol>${res.others.map((o) => `<li>${o.pos ? `<span class="p">${esc(o.pos)}</span>` : ''}${esc(o.def)}</li>`).join('')}</ol></details>` : ''}`;
    }
    wireHeader(c, word);
    c.querySelectorAll('.chip').forEach((b) => {
      b.onclick = () => {
        const w = b.dataset.w;
        if (target) {
          if (replaceWord(target, w)) closeCard();
        } else {
          stack.push(() => { stack.pop(); renderWord(c, word, ctx, rect, target, res); relayout(); });
          const sub = ctx && ctx.sentence ? { ...ctx, sentence: ctx.sentence.replace(new RegExp(`\\b${word}\\b`), w) } : {};
          showWordCard(w, sub, rect, null, true);
        }
      };
    });
    const d = c.querySelector('details');
    if (d) d.addEventListener('toggle', relayout);
    relayout();
  }

  // ---------------- "explain all words in this sentence" panel ----------------
  // items: [{ word, ctx, target? }]
  function showSentencePanel(title, sentence, items, rect, fromStack) {
    if (!fromStack) stack = [];
    const c = openCard(rect, true);
    const my = ++token;
    const render = () => showSentencePanel(title, sentence, items, rect, true);
    if (!items.length) {
      c.innerHTML = `${header(title, { small: true })}
        ${sentence ? `<div class="sent" style="margin-top:2px">${esc(sentence.slice(0, 260))}</div>` : ''}
        <div class="muted" style="margin-top:10px">All the words here are everyday words — nothing tricky! Double-click any word to see its meaning anyway.</div>`;
      wireHeader(c, '');
      place(c, rect);
      return;
    }
    c.innerHTML = `${header(title, { small: true })}
      ${sentence ? `<div class="sent" style="margin-top:2px">${esc(sentence.length > 260 ? `${sentence.slice(0, 260)}…` : sentence)}</div>` : ''}
      <div class="rows" style="margin-top:6px">${items.map((it, i) => `
        <div class="row" data-i="${i}">
          <div class="rw"><b data-i="${i}">${esc(it.word)}</b><span class="pos"></span></div>
          <div class="rd"><div class="skel" style="width:80%;margin:4px 0"></div></div>
          <div class="chips"></div>
        </div>`).join('')}</div>
      ${items.some((i) => i.target) ? '<div class="foot">Click a synonym to swap it into your text.</div>' : ''}`;
    wireHeader(c, '');
    place(c, rect);
    c.querySelectorAll('.rw b').forEach((b) => {
      b.onclick = () => {
        const it = items[+b.dataset.i];
        stack.push(render);
        showWordCard(it.word, it.ctx, rect, it.target, true);
      };
    });
    items.forEach((it, i) => {
      lookup(it.word, it.ctx).then((res) => {
        if (my !== token) return;
        const row = c.querySelector(`.row[data-i="${i}"]`);
        if (!row) return;
        const rd = row.querySelector('.rd');
        if (isEveryday(res) && items.length > 1) {
          row.remove();
          if (!c.querySelector('.row')) c.querySelector('.rows').innerHTML = '<div class="muted">All the words here are everyday words — nothing tricky!</div>';
          relayout();
          return;
        }
        if (res.error || !res.best) { rd.innerHTML = '<span class="muted">No meaning found.</span>'; return; }
        row.querySelector('.pos').innerHTML = res.pos ? `<span class="tag">${esc(res.pos)}</span>` : '';
        rd.textContent = res.best.def;
        const syns = (res.synonyms || []).slice(0, 4).map((s) => (it.target ? inflectLike(it.word, res.lemma, s) : s));
        const chips = row.querySelector('.chips');
        chips.innerHTML = syns.map((s) => `<button class="chip" data-w="${esc(s)}">${esc(s)}</button>`).join('');
        chips.querySelectorAll('.chip').forEach((b) => {
          b.onclick = () => {
            if (it.target) {
              if (replaceWord(it.target, b.dataset.w)) { closeCard(); scheduleAnalyze(50); }
            } else {
              stack.push(render);
              showWordCard(b.dataset.w, it.ctx, rect, null, true);
            }
          };
        });
        relayout();
      });
    });
  }

  function wordsToItems(text, baseIndex, targetFor) {
    const seen = new Set();
    const items = [];
    for (const m of text.matchAll(WORD_RE)) {
      const w = m[0].replace(/[’']s$/, '');
      const k = w.toLowerCase();
      if (!isInteresting(w) || seen.has(k)) continue;
      seen.add(k);
      const { sentence, start } = sentenceAround(text, m.index);
      items.push({ word: w, ctx: ctxFor(sentence, m.index - start), target: targetFor ? targetFor(w, baseIndex + m.index) : null });
      if (items.length >= 12) break;
    }
    return items;
  }

  // ---------------- reading: double-click ----------------
  document.addEventListener('dblclick', (e) => {
    if (!S.enabled || !S.dblclick || inUI(e)) return;
    const t = e.composedPath()[0];
    const f = editableRoot(t);
    const pointer = { left: e.clientX - 12, right: e.clientX + 12, top: e.clientY - 14, bottom: e.clientY + 10 };
    setTimeout(() => {
      if (isPlainField(f)) {
        const v = f.value || '';
        const [s, en] = trimSpan(v, f.selectionStart, f.selectionEnd);
        const word = v.slice(s, en);
        if (!isSingleWord(word)) return;
        const { sentence, start } = sentenceAround(v, s);
        showWordCard(word, ctxFor(sentence, s - start), pointer, { el: f, start: s, word });
        return;
      }
      const sel = window.getSelection();
      if (!sel || !sel.rangeCount) return;
      const raw = sel.toString();
      const word = raw.trim().replace(/^[^A-Za-z]+|[^A-Za-z]+$/g, '');
      if (!isSingleWord(word)) return;
      const range = sel.getRangeAt(0);
      let rect = range.getBoundingClientRect();
      if (!rect || (!rect.width && !rect.height)) rect = pointer;
      if (f) {
        const fl = flatten(f);
        let s = domToIndex(fl, range.startContainer, range.startOffset);
        s = nearestIndexOf(fl.text, word, s);
        if (s < 0) return;
        const { sentence, start } = sentenceAround(fl.text, s);
        showWordCard(word, ctxFor(sentence, s - start), rect, { el: f, start: s, word });
      } else {
        showWordCard(word, ctxFromRange(range), rect, null);
      }
    }, 0);
  }, true);

  // ---------------- reading: point at a word and tap Ctrl (or move with Ctrl held) ----------------
  let mx = -1;
  let my = -1;
  let hoverT = 0;
  let ctrlAlone = false;
  let lastHover = '';
  document.addEventListener('mousemove', (e) => {
    mx = e.clientX;
    my = e.clientY;
    if (!S.enabled || !S.hover || !e.ctrlKey || inUI(e)) return;
    clearTimeout(hoverT);
    hoverT = setTimeout(() => hoverAt(mx, my), 260);
  }, { passive: true, capture: true });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { if (card) closeCard(); hideExplainBtn(); hidePill(); return; }
    ctrlAlone = e.key === 'Control' && !e.repeat ? true : (e.key === 'Control' ? ctrlAlone : false);
  }, true);
  document.addEventListener('keyup', (e) => {
    if (e.key === 'Control' && ctrlAlone && S.enabled && S.hover && mx >= 0) { lastHover = ''; hoverAt(mx, my); }
    ctrlAlone = false;
  }, true);
  document.addEventListener('mousedown', () => { ctrlAlone = false; }, true);

  function wordAtPoint(x, y) {
    let node;
    let off;
    if (document.caretPositionFromPoint) {
      const p = document.caretPositionFromPoint(x, y);
      if (!p) return null;
      node = p.offsetNode;
      off = p.offset;
    } else if (document.caretRangeFromPoint) {
      const r = document.caretRangeFromPoint(x, y);
      if (!r) return null;
      node = r.startContainer;
      off = r.startOffset;
    }
    if (!node || node.nodeType !== 3) return null;
    const t = node.data;
    let s = off;
    let e = off;
    while (s > 0 && isWordChar(t[s - 1])) s--;
    while (e < t.length && isWordChar(t[e])) e++;
    [s, e] = trimSpan(t, s, e);
    if (e <= s) return null;
    const r = document.createRange();
    r.setStart(node, s);
    r.setEnd(node, e);
    const b = r.getBoundingClientRect();
    if (x < b.left - 2 || x > b.right + 2 || y < b.top - 2 || y > b.bottom + 2) return null;
    return { word: t.slice(s, e), range: r, rect: b };
  }
  function hoverAt(x, y) {
    if (host.matches(':hover')) return;
    const hit = wordAtPoint(x, y);
    if (!hit || !isSingleWord(hit.word)) return;
    const key = `${hit.word}@${Math.round(hit.rect.left)},${Math.round(hit.rect.top)}`;
    if (key === lastHover && card) return;
    lastHover = key;
    showWordCard(hit.word, ctxFromRange(hit.range), hit.rect, null);
  }

  // ---------------- reading: select a sentence -> "Explain words" ----------------
  let explainBtn = null;
  function hideExplainBtn() { if (explainBtn) explainBtn.remove(); explainBtn = null; }
  document.addEventListener('mouseup', (e) => {
    if (!S.enabled || !S.explain || inUI(e) || e.detail === 2 || e.button !== 0) return;
    setTimeout(() => {
      const sel = window.getSelection();
      if (!sel || sel.isCollapsed || !sel.rangeCount) return;
      const anchor = sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
      if (anchor && editableRoot(anchor)) return;
      const text = sel.toString().replace(/\s+/g, ' ').trim();
      const n = (text.match(WORD_RE) || []).length;
      if (n < 2 || text.length > 2000) return;
      const range = sel.getRangeAt(0).cloneRange();
      const rects = range.getClientRects();
      const last = rects[rects.length - 1] || range.getBoundingClientRect();
      mount();
      hideExplainBtn();
      explainBtn = el(`<button class="explain">${ICON.book}Explain words</button>`);
      layer.appendChild(explainBtn);
      explainBtn.style.left = `${Math.min(last.right + 6, window.innerWidth - explainBtn.offsetWidth - 8)}px`;
      explainBtn.style.top = `${Math.min(last.bottom + 6, window.innerHeight - 40)}px`;
      explainBtn.onclick = () => {
        hideExplainBtn();
        // a short fragment: use the whole sentence around it for context
        let ctxText = text;
        if (n < 6) {
          const full = ctxFromRange(range).sentence;
          if (full && full.includes(text)) ctxText = full;
        }
        const items = wordsToItems(text, 0, null).map((it) => {
          if (ctxText === text) return it;
          const i = ctxText.indexOf(it.word);
          return { ...it, ctx: i >= 0 ? ctxFor(ctxText, i) : it.ctx };
        });
        showSentencePanel('Words in this text', ctxText, items, range.getBoundingClientRect());
      };
    }, 10);
  }, true);

  document.addEventListener('mousedown', (e) => {
    if (inUI(e)) return;
    hideExplainBtn();
    if (card) closeCard();
    hidePill();
  }, true);
  window.addEventListener('scroll', () => { if (card) closeCard(); hideExplainBtn(); positionBadge(); }, { capture: true, passive: true });
  window.addEventListener('resize', () => { relayout(); positionBadge(); });

  // ---------------- typing assistant ----------------
  let field = null;
  let badge = null;
  let pill = null;
  let pillWord = '';
  let analyzeT = 0;
  let pillT = 0;
  let analysis = null;
  let analyzeSeq = 0;

  function deepActive() {
    let a = document.activeElement;
    while (a && a.shadowRoot && a.shadowRoot.activeElement) a = a.shadowRoot.activeElement;
    return a;
  }
  function refreshTyping() {
    if (!S.enabled || !S.typing) { detachField(); return; }
    const a = deepActive();
    const f = editableRoot(a);
    if (f && f !== field) attachField(f);
  }
  document.addEventListener('focusin', (e) => {
    const f = editableRoot(e.composedPath()[0]);
    if (f) attachField(f);
  }, true);
  document.addEventListener('focusout', () => {
    setTimeout(() => {
      const a = deepActive();
      if (field && (!a || editableRoot(a) !== field)) detachField();
    }, 200);
  }, true);

  function attachField(f) {
    if (!S.enabled || !S.typing) return;
    if (field === f) return;
    detachField();
    field = f;
    mount();
    badge = el(`<button class="badge idle" title="Synomeans — words in this sentence">${ICON.book}<span class="n" style="display:none"></span></button>`);
    layer.appendChild(badge);
    badge.onclick = openTypingPanel;
    positionBadge();
    scheduleAnalyze(300);
  }
  function detachField() {
    field = null;
    analysis = null;
    if (badge) badge.remove();
    badge = null;
    hidePill();
  }
  function positionBadge() {
    if (!badge || !field) return;
    if (!field.isConnected) { detachField(); return; }
    const r = field.getBoundingClientRect();
    const hidden = r.width < 80 || r.height < 16 || r.bottom < 0 || r.top > window.innerHeight;
    badge.style.display = hidden ? 'none' : 'flex';
    if (hidden) return;
    const tall = r.height > 44;
    const x = r.right - 34;
    const y = tall ? r.bottom - 34 : r.top + (r.height - 26) / 2;
    badge.style.left = `${Math.max(4, Math.min(x, window.innerWidth - 30))}px`;
    badge.style.top = `${Math.max(4, Math.min(y, window.innerHeight - 30))}px`;
    if (pill) positionPill();
  }

  const fieldEventMatches = (e) => field && (e.composedPath().includes(field));
  document.addEventListener('input', (e) => { if (fieldEventMatches(e)) { hidePill(); scheduleAnalyze(700); positionBadge(); } }, true);
  document.addEventListener('keyup', (e) => { if (fieldEventMatches(e) && /^Arrow|Home|End/.test(e.key)) scheduleAnalyze(400); }, true);
  document.addEventListener('mouseup', (e) => { if (fieldEventMatches(e)) scheduleAnalyze(300); }, true);

  function scheduleAnalyze(ms) {
    clearTimeout(analyzeT);
    analyzeT = setTimeout(analyze, ms);
  }

  function analyze() {
    if (!field || !badge) return;
    const f = field;
    const { text, caret } = fieldState(f);
    if (!text.trim()) { setBadge(0); analysis = null; return; }
    const { sentence, start } = sentenceAround(text, Math.max(0, caret - 1));
    const targetFor = (w, abs) => ({ el: f, start: abs, word: w });
    const items = wordsToItems(sentence, start, targetFor);
    const seq = ++analyzeSeq;
    analysis = { sentence, items };
    Promise.all(items.map((it) => lookup(it.word, it.ctx))).then((results) => {
      if (seq !== analyzeSeq) return;
      const rare = items.filter((it, i) => !isEveryday(results[i]) && !results[i].error);
      analysis = { sentence, items: rare };
      setBadge(rare.length);
    });

    // live hint for the word just typed
    let last = null;
    for (const m of sentence.matchAll(WORD_RE)) {
      const abs = start + m.index;
      if (abs + m[0].length <= caret) last = { word: m[0].replace(/[’']s$/, ''), abs, local: m.index };
    }
    const justTyped = last && last.abs + last.word.length >= caret - 2;
    if (justTyped && isInteresting(last.word) && last.word.toLowerCase() !== pillWord) {
      showPill(last.word, ctxFor(sentence, last.local), targetFor(last.word, last.abs));
    }
  }
  function setBadge(n) {
    if (!badge) return;
    badge.classList.toggle('idle', n === 0);
    const c = badge.querySelector('.n');
    c.style.display = n ? 'block' : 'none';
    c.textContent = n > 9 ? '9+' : String(n);
    badge.title = n ? `${n} word${n > 1 ? 's' : ''} you can look up in this sentence` : 'Synomeans — keep typing';
  }

  function openTypingPanel() {
    if (!field) return;
    hidePill();
    const r = badge.getBoundingClientRect();
    const rect = { left: r.right - 400, right: r.right, top: r.top, bottom: r.bottom };
    const a = analysis || { sentence: '', items: [] };
    showSentencePanel('Words in this sentence', a.sentence, a.items, rect);
  }

  function hidePill() { if (pill) pill.remove(); pill = null; clearTimeout(pillT); }
  function positionPill() {
    if (!pill || !badge) return;
    const b = badge.getBoundingClientRect();
    const w = pill.offsetWidth;
    const h = pill.offsetHeight;
    let top = b.top - h - 8;
    if (top < 6) top = b.bottom + 8;
    pill.style.left = `${Math.max(6, Math.min(b.right - w, window.innerWidth - w - 6))}px`;
    pill.style.top = `${top}px`;
  }
  async function showPill(word, ctx, target) {
    pillWord = word.toLowerCase();
    const res = await lookup(word, ctx);
    if (!field || field !== target.el || pillWord !== word.toLowerCase() || !res.best || !(res.synonyms || []).length || isEveryday(res)) return;
    hidePill();
    const syns = res.synonyms.slice(0, 4).map((s) => inflectLike(word, res.lemma, s));
    pill = el(`<div class="pill"><b title="See full meaning">${esc(word)}</b><span class="d" title="${esc(res.best.def)}">${esc(res.best.def)}</span>
      ${syns.map((s) => `<button class="chip" data-w="${esc(s)}">${esc(s)}</button>`).join('')}</div>`);
    layer.appendChild(pill);
    positionPill();
    pill.querySelector('b').onclick = () => {
      const r = pill.getBoundingClientRect();
      hidePill();
      showWordCard(word, ctx, r, target);
    };
    pill.querySelectorAll('.chip').forEach((b) => {
      b.onclick = () => { replaceWord(target, b.dataset.w); hidePill(); scheduleAnalyze(100); };
    });
    pillT = setTimeout(hidePill, 9000);
  }
})();
