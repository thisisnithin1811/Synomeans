// Synomeans — background service worker.
// Looks words up in two free, key-less dictionaries and picks the meaning
// that best fits the sentence the word was found in.
//   • dictionaryapi.dev  – definitions, examples, phonetics, per-sense synonyms
//   • datamuse.com       – WordNet definitions, base forms, context-aware synonyms

const API_DICT = 'https://api.dictionaryapi.dev/api/v2/entries/en/';
const API_DM = 'https://api.datamuse.com/words';
const enc = encodeURIComponent;

const POS_NAME = { n: 'noun', v: 'verb', adj: 'adjective', adv: 'adverb' };

const STOP = new Set(`a an the and or but if of to in on at by for with from as is are was were be been
being it its this that these those i you he she we they me him her us them my your his our their not no
so do does did have has had will would can could should may might must shall than then there here what
which who whom whose when where why how all any some each every more most other such only own same too
very just also into over under about after before up down out off again once one someone something
used use way thing things make makes made`.split(/\s+/));

const DET = new Set('the a an this that these those my your his her its our their some any every each no another whose'.split(' '));
const MODAL = new Set(["to", "can", "could", "will", "would", "shall", "should", "may", "might", "must", "do", "does", "did",
  "don't", "doesn't", "didn't", "won't", "can't", "cannot", "let", "please", "not", "never"]);
const PRON = new Set('i you we they he she who people'.split(' '));
const BE = new Set(`is are was were be been being am seems seemed seem looks looked look feels felt feel become became
remain remained very so too quite rather more most less least really extremely pretty fairly highly`.split(/\s+/));

// ---------- helpers ----------

async function getJSON(url, ms = 8000, retries = 1) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), ms);
  try {
    const r = await fetch(url, { signal: ctl.signal });
    if (r.status === 429 || r.status >= 500) throw new Error('busy');
    if (!r.ok) return null; // 404 = word not in this dictionary
    return await r.json();
  } catch (_) {
    if (retries > 0) {
      await new Promise((res) => setTimeout(res, 400));
      return getJSON(url, ms, retries - 1);
    }
    return null;
  } finally {
    clearTimeout(t);
  }
}

function stem(w) {
  w = w.toLowerCase().replace(/[’']s$/, '');
  const s = w.replace(/(ing|ed|es|s|ly|er|est)$/, '');
  if (s.length >= 4) w = s;
  return w.length > 5 ? w.slice(0, 5) : w;
}

function tokens(s) {
  return (String(s || '').toLowerCase().match(/[a-z][a-z'-]+/g) || [])
    .filter((w) => w.length > 2 && !STOP.has(w))
    .map(stem);
}

function guessLemmas(w) {
  const c = [];
  if (/ies$/.test(w)) c.push(w.slice(0, -3) + 'y');
  if (/ied$/.test(w)) c.push(w.slice(0, -3) + 'y');
  if (/(ses|xes|ches|shes|zes)$/.test(w)) c.push(w.slice(0, -2));
  if (/s$/.test(w) && !/ss$/.test(w)) c.push(w.slice(0, -1));
  if (/ed$/.test(w)) {
    if (/(.)\1ed$/.test(w)) c.push(w.slice(0, -3));
    c.push(w.slice(0, -1), w.slice(0, -2));
  }
  if (/ing$/.test(w)) {
    const b = w.slice(0, -3);
    if (/(.)\1$/.test(b)) c.push(b.slice(0, -1));
    c.push(b + 'e', b);
  }
  if (/ly$/.test(w)) c.push(w.slice(0, -2));
  return [...new Set(c)].filter((x) => x.length > 2 && x !== w);
}

function guessPos(word, ctx) {
  const g = { noun: 0, verb: 0, adjective: 0, adverb: 0 };
  const L = (ctx.left || '').toLowerCase();
  const R = (ctx.right || '').toLowerCase();
  if (DET.has(L)) {
    const nextIsContent = R && !STOP.has(R) && !['of', 'and', 'or', 'but', 'to'].includes(R) && !/ly$/.test(R);
    if (nextIsContent) { g.adjective += 1.3; g.noun += 0.4; } // "a bright student"
    else { g.noun += 1; g.adjective += 0.3; } // "the bank of"
  }
  if (MODAL.has(L)) g.verb += 1.2;
  if (PRON.has(L)) g.verb += 0.8;
  if (BE.has(L)) {
    g.adjective += 0.8;
    if (/(ing|ed)$/.test(word)) g.verb += 0.6;
  }
  if (/ly$/.test(word)) g.adverb += 1;
  if (/(tion|sion|ment|ness|ity|ance|ence|ship|ism|hood)s?$/.test(word)) g.noun += 1;
  if (/(ous|ful|ive|able|ible|ic|al|less|ish)$/.test(word)) g.adjective += 0.8;
  if (/(ize|ise|ify|ate)s?$/.test(word)) g.verb += 0.4;
  if (DET.has(R) || ['him', 'her', 'them', 'us', 'me', 'it'].includes(R)) g.verb += 0.6;
  if (['of', 'is', 'are', 'was', 'were', 'has', 'have'].includes(R)) g.noun += 0.5;
  if (['and', 'or'].includes(L) || ['and', 'or'].includes(R)) { /* coordination: no signal */ }
  return g;
}

// ---------- data sources ----------

async function datamuseInfo(w) {
  const r = await getJSON(`${API_DM}?sp=${enc(w)}&md=dpf&qe=sp&max=1`);
  const it = Array.isArray(r) && r[0];
  if (!it || String(it.word).toLowerCase() !== w) return null;
  const defs = (it.defs || []).map((d) => {
    const [p, ...rest] = d.split('\t');
    return { pos: POS_NAME[p] || p, def: rest.join(' ').trim(), example: '', synonyms: [], groupSyns: [] };
  });
  const tags = it.tags || [];
  const f = tags.find((t) => t.startsWith('f:'));
  return { headword: it.defHeadword ? String(it.defHeadword).toLowerCase() : null, defs, freq: f ? parseFloat(f.slice(2)) : null };
}

async function dictEntries(w) {
  const r = await getJSON(API_DICT + enc(w));
  if (!Array.isArray(r) || !r.length) return null;
  let phonetic = '';
  const senses = [];
  for (const en of r) {
    if (!phonetic) phonetic = en.phonetic || (en.phonetics || []).map((p) => p.text).find(Boolean) || '';
    for (const m of en.meanings || []) {
      for (const d of m.definitions || []) {
        senses.push({
          pos: m.partOfSpeech || '',
          def: d.definition || '',
          example: d.example || '',
          synonyms: d.synonyms || [],
          groupSyns: m.synonyms || [],
          headword: en.word || w,
        });
      }
    }
  }
  return senses.length ? { phonetic, senses: senses.slice(0, 40) } : null;
}

function dmList(r) {
  if (!Array.isArray(r)) return [];
  const scores = r.map((x) => x.score || 0).sort((a, b) => a - b);
  const median = scores[Math.floor(scores.length / 2)] || 0;
  return r
    .filter((x) => x && x.word && x.word.split(' ').length <= 2)
    .map((x) => ({
      word: x.word,
      syn: (x.tags || []).includes('syn'),
      boosted: (x.score || 0) > median * 1.5,
      pos: (x.tags || []).filter((t) => POS_NAME[t]).map((t) => POS_NAME[t]),
    }));
}

// Words that "mean like" the word, ranked by the surrounding words.
async function contextSynonyms(lemma, ctx) {
  let url = `${API_DM}?ml=${enc(lemma)}&md=p&max=40`;
  if (ctx.left) url += `&lc=${enc(ctx.left.toLowerCase())}`;
  if (ctx.right) url += `&rc=${enc(ctx.right.toLowerCase())}`;
  const topics = [...new Set((String(ctx.sentence || '').toLowerCase().match(/[a-z]{4,}/g) || [])
    .filter((w) => !STOP.has(w) && w !== lemma))].slice(0, 5);
  if (topics.length) url += `&topics=${enc(topics.join(','))}`;
  return dmList(await getJSON(url));
}

// Reverse dictionary: words whose meaning matches a definition.
async function wordsForMeaning(def) {
  const q = String(def).replace(/\([^)]*\)/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 120);
  if (!q) return [];
  return dmList(await getJSON(`${API_DM}?ml=${enc(q)}&md=p&max=25`));
}

// "To reduce, lessen, or decrease; to make less severe" -> reduce, lessen, decrease
function synonymsInsideDefinition(def) {
  const out = [];
  for (let seg of String(def).replace(/\([^)]*\)/g, ' ').split(/[,;:.]/)) {
    seg = seg.trim().toLowerCase()
      .replace(/^(or|and)\s+/, '')
      .replace(/^(to|a|an|the)\s+/, '')
      .replace(/^(very|extremely|highly|quite)\s+/, '');
    if (/^[a-z][a-z-]{2,}$/.test(seg) && !STOP.has(seg)) out.push(seg);
  }
  return out;
}

function editDistance(a, b) {
  if (Math.abs(a.length - b.length) > 2) return 3;
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i]);
  for (let j = 1; j <= b.length; j++) d[0][j] = j;
  for (let i = 1; i <= a.length; i++) {
    for (let j = 1; j <= b.length; j++) {
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
  }
  return d[a.length][b.length];
}

// ---------- main lookup ----------

const cache = new Map();

async function lookup(rawWord, ctx = {}) {
  const word = String(rawWord || '').trim().replace(/^[^A-Za-z]+|[^A-Za-z]+$/g, '');
  if (!word || word.length > 45) return { error: 'Not a word' };
  const key = [word.toLowerCase(), (ctx.left || '').toLowerCase(), (ctx.right || '').toLowerCase(), (ctx.sentence || '').length].join('|');
  if (cache.has(key)) return cache.get(key);
  const p = doLookup(word, ctx).catch((e) => ({ error: String(e && e.message || e) }));
  cache.set(key, p);
  if (cache.size > 600) cache.delete(cache.keys().next().value);
  const res = await p;
  if (res.error) cache.delete(key);
  return res;
}

async function firstDict(cands) {
  const all = await Promise.all(cands.map((c) => dictEntries(c)));
  const i = all.findIndex(Boolean);
  return i < 0 ? null : { lemma: cands[i], dict: all[i] };
}

async function doLookup(word, ctx) {
  const lower = word.toLowerCase().replace(/[’']s$/, '');
  const inflected = /(ing|ed|ies|es|s)$/.test(lower) && lower.length > 4;
  const [dm, dictSelf, guessed] = await Promise.all([
    datamuseInfo(lower),
    dictEntries(lower),
    /(ing|ed)$/.test(lower) ? firstDict(guessLemmas(lower).slice(0, 3)) : null,
  ]);

  let lemma = (dm && dm.headword) || (guessed && guessed.lemma) || lower;
  const synP = contextSynonyms(lemma, ctx);

  // Base form of an inflected word ("running" -> "run") carries the verb senses.
  let dictLemma = guessed && guessed.lemma === lemma ? guessed.dict : null;
  if (!dictLemma && lemma !== lower) dictLemma = await dictEntries(lemma);
  if (!dictSelf && !dictLemma && inflected) {
    const g = await firstDict(guessLemmas(lower).slice(0, 3));
    if (g) { lemma = g.lemma; dictLemma = g.dict; }
  }

  const senses = [];
  if (dictSelf) senses.push(...dictSelf.senses);
  if (dictLemma) senses.push(...dictLemma.senses);
  const phonetic = (dictSelf && dictSelf.phonetic) || (dictLemma && dictLemma.phonetic) || '';
  // WordNet senses fill parts of speech the dictionary lacks (or everything, if it had nothing)
  if (dm && dm.defs.length) {
    const have = new Set(senses.map((s) => s.pos));
    for (const d of dm.defs) if (!have.has(d.pos)) senses.push(d);
  }

  const ctxSyns = await synP;
  if (!senses.length) {
    return { word, lemma, notFound: true, freq: dm ? dm.freq : null, synonyms: ctxSyns.filter((s) => s.syn).slice(0, 8).map((s) => s.word) };
  }

  // ---- choose the sense that fits the sentence ----
  const posG = guessPos(lower, ctx);
  const ctxTokens = new Set(tokens(ctx.sentence || '').filter((t) => t !== stem(lower) && t !== stem(lemma)));
  const votes = ctxSyns.filter((s) => s.boosted).slice(0, 8).map((s) => s.word.toLowerCase());
  const posRank = {};
  let bi = 0;
  let bs = -Infinity;
  senses.forEach((s, i) => {
    const r = (posRank[s.pos] = (posRank[s.pos] ?? -1) + 1);
    let score = (posG[s.pos] || 0) * 2;
    const bag = new Set(tokens(`${s.def} ${s.example} ${(s.synonyms || []).join(' ')}`));
    // overlap between the sentence and this meaning (Lesk), damped for very long definitions
    const lesk = 1.6 / Math.max(1, Math.sqrt(bag.size / 8));
    for (const t of ctxTokens) if (bag.has(t)) score += lesk;
    const sSyn = new Set((s.synonyms || []).map((x) => x.toLowerCase()));
    votes.forEach((w, rank) => { if (sSyn.has(w) || bag.has(stem(w))) score += 0.6 * (1 - rank / 10); });
    score += 1 / (i + 1) + 0.8 / (r + 1); // dictionaries list common senses first
    if (s.headword && s.headword.toLowerCase() === lower) score += 0.2;
    if (/\b(obsolete|archaic|dated|rare|slang|vulgar|dialect(al)?|scientology|heraldry|nautical)\b/i.test(s.def)) score -= 1.2;
    if (score > bs) { bs = score; bi = i; }
  });
  const best = senses[bi];

  // ---- synonyms for THIS meaning ----
  const reverse = await wordsForMeaning(best.def);
  const defStems = new Set(tokens(best.def));
  const out = [];
  const seen = new Set();
  const usedStems = new Set([stem(lower), stem(lemma)]);
  const add = (w) => {
    const k = String(w || '').toLowerCase().trim();
    if (!k || seen.has(k) || out.length >= 8 || STOP.has(k)) return;
    if (k === lower || k === lemma || usedStems.has(stem(k))) return;
    if (!k.includes(' ') && (editDistance(k, lower) <= 2 || editDistance(k, lemma) <= 2) && k.length < 9) return;
    seen.add(k);
    usedStems.add(stem(k));
    out.push(k);
  };
  const posOk = (s) => !s.pos.length || !best.pos || s.pos.includes(best.pos);
  const synSet = new Set(ctxSyns.filter((s) => s.syn).map((s) => s.word.toLowerCase()));

  const samePos = senses.filter((s) => s.pos === best.pos).length;
  const strictPos = (s) => s.pos.length && s.pos.includes(best.pos);

  (best.synonyms || []).forEach(add);
  synonymsInsideDefinition(best.def).forEach(add);
  reverse.filter((s) => synSet.has(s.word.toLowerCase())).forEach((s) => add(s.word));
  // few meanings for this part of speech -> the thesaurus list is safe to use
  if (samePos <= 3) ctxSyns.filter((s) => s.syn && posOk(s)).forEach((s) => add(s.word));
  if (out.length < 3) reverse.filter((s) => strictPos(s) && !defStems.has(stem(s.word)) && !s.word.includes(' ')).slice(0, 2).forEach((s) => add(s.word));
  if (out.length < 4) (best.groupSyns || []).forEach(add);
  if (out.length < 3) ctxSyns.filter((s) => s.syn && posOk(s)).forEach((s) => add(s.word));

  const others = [];
  const seenDefs = new Set([best.def]);
  for (const s of senses) {
    if (seenDefs.has(s.def) || others.length >= 6) continue;
    seenDefs.add(s.def);
    others.push({ pos: s.pos, def: s.def });
  }

  return {
    word,
    lemma,
    phonetic,
    pos: best.pos,
    freq: dm ? dm.freq : null, // uses per million words; high = everyday word
    best: { def: best.def, example: best.example || '' },
    others,
    synonyms: out,
  };
}

// ---------- history (for the popup) ----------

async function remember(res) {
  try {
    const { history = [] } = await chrome.storage.local.get('history');
    const w = (res.baseForm || res.lemma || res.word).toLowerCase();
    const next = [{ word: w, def: res.best.def, t: Date.now() }, ...history.filter((h) => h.word !== w)].slice(0, 60);
    await chrome.storage.local.set({ history: next });
  } catch (_) { /* ignore */ }
}

if (typeof chrome !== 'undefined' && chrome.runtime && chrome.runtime.onMessage) {
  chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (!msg || msg.type !== 'lookup') return false;
    lookup(msg.word, msg.ctx || {}).then((res) => {
      if (msg.record && res && res.best) remember(res);
      sendResponse(res);
    });
    return true; // async response
  });
  // Clear the API key and model that older versions saved.
  chrome.runtime.onInstalled.addListener(() => { chrome.storage.local.remove(['apiKey', 'aiModel']); });
}

// exported for tests in Node
if (typeof module !== 'undefined') module.exports = { lookup, guessPos, guessLemmas };
