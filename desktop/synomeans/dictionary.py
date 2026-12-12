"""Word lookup: the meaning that fits the sentence, plus synonyms.

Offline first (see offline.py): WordNet + a small on-device model, usually under 30 ms.
Online fallback, for words WordNet doesn't have (slang, new words), from free sources:
  * dictionaryapi.dev - definitions, examples, phonetics, per-sense synonyms
  * datamuse.com      - WordNet definitions, base forms, word frequency, context-ranked synonyms
"""
from __future__ import annotations

import json
import math
import re
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from . import offline

API_DICT = "https://api.dictionaryapi.dev/api/v2/entries/en/"
API_DM = "https://api.datamuse.com/words"
POS_NAME = {"n": "noun", "v": "verb", "adj": "adjective", "adv": "adverb"}
UA = {"User-Agent": "Synomeans/1.0 (desktop dictionary)"}

STOP = set("""a an the and or but if of to in on at by for with from as is are was were be been
being it its this that these those i you he she we they me him her us them my your his our their not no
so do does did have has had will would can could should may might must shall than then there here what
which who whom whose when where why how all any some each every more most other such only own same too
very just also into over under about after before up down out off again once one someone something
used use way thing things make makes made""".split())
DET = set("the a an this that these those my your his her its our their some any every each no another whose".split())
MODAL = set(["to", "can", "could", "will", "would", "shall", "should", "may", "might", "must", "do", "does", "did",
             "don't", "doesn't", "didn't", "won't", "can't", "cannot", "let", "please", "not", "never"])
PRON = set("i you we they he she who people".split())
BE = set("""is are was were be been being am seems seemed seem looks looked look feels felt feel become became
remain remained very so too quite rather more most less least really extremely pretty fairly highly""".split())

RARE_MAX = 30.0     # words used more than 30 times per million are everyday words (no need to explain)
TYPING_MAX = 120.0  # while typing, offer synonyms for words up to this common ("beautiful", "mention")

_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="dict")


# ---------------------------------------------------------------- helpers

def _get_json(url: str, timeout: float = 3.0, retries: int = 0):
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code not in (429, 500, 502, 503, 504):
                return None
        except Exception:
            pass
        if attempt < retries:
            time.sleep(0.4)
    return None


def stem(w: str) -> str:
    w = re.sub(r"[’']s$", "", w.lower())
    s = re.sub(r"(ing|ed|es|s|ly|er|est)$", "", w)
    if len(s) >= 4:
        w = s
    return w[:5] if len(w) > 5 else w


def tokens(s: str) -> list[str]:
    return [stem(w) for w in re.findall(r"[a-z][a-z'-]+", (s or "").lower()) if len(w) > 2 and w not in STOP]


def guess_lemmas(w: str) -> list[str]:
    c = []
    if w.endswith("ies") or w.endswith("ied"):
        c.append(w[:-3] + "y")
    if re.search(r"(ses|xes|ches|shes|zes)$", w):
        c.append(w[:-2])
    if w.endswith("s") and not w.endswith("ss"):
        c.append(w[:-1])
    if w.endswith("ed"):
        if re.search(r"(.)\1ed$", w):
            c.append(w[:-3])
        c += [w[:-1], w[:-2]]
    if w.endswith("ing"):
        b = w[:-3]
        if re.search(r"(.)\1$", b):
            c.append(b[:-1])
        c += [b + "e", b]
    if w.endswith("ly"):
        c.append(w[:-2])
    out = []
    for x in c:
        if len(x) > 2 and x != w and x not in out:
            out.append(x)
    return out


def guess_pos(word: str, ctx: dict) -> dict:
    g = {"noun": 0.0, "verb": 0.0, "adjective": 0.0, "adverb": 0.0}
    L = (ctx.get("left") or "").lower()
    R = (ctx.get("right") or "").lower()
    if L in DET:
        next_is_content = R and R not in STOP and R not in ("of", "and", "or", "but", "to") and not R.endswith("ly")
        if next_is_content:
            g["adjective"] += 1.3   # "a bright student"
            g["noun"] += 0.4
        else:
            g["noun"] += 1          # "the bank of"
            g["adjective"] += 0.3
    if L in MODAL:
        g["verb"] += 1.2
    if L in PRON:
        g["verb"] += 0.8
    if L in BE:
        g["adjective"] += 0.8
        if re.search(r"(ing|ed)$", word):
            g["verb"] += 0.6
    if word.endswith("ly"):
        g["adverb"] += 1
    if re.search(r"(tion|sion|ment|ness|ity|ance|ence|ship|ism|hood)s?$", word):
        g["noun"] += 1
    if re.search(r"(ous|ful|ive|able|ible|ic|al|less|ish)$", word):
        g["adjective"] += 0.8
    if re.search(r"(ize|ise|ify|ate)s?$", word):
        g["verb"] += 0.4
    if R in DET or R in ("him", "her", "them", "us", "me", "it"):
        g["verb"] += 0.6
    if R in ("of", "is", "are", "was", "were", "has", "have"):
        g["noun"] += 0.5
    return g


def edit_distance(a: str, b: str) -> int:
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


# ---------------------------------------------------------------- sources

def datamuse_info(w: str):
    r = _get_json(f"{API_DM}?sp={urllib.parse.quote(w)}&md=dpf&qe=sp&max=1")
    if not r or str(r[0].get("word", "")).lower() != w:
        return None
    it = r[0]
    defs = []
    for d in it.get("defs", []) or []:
        p, _, rest = d.partition("\t")
        defs.append({"pos": POS_NAME.get(p, p), "def": rest.strip(), "example": "", "synonyms": [], "groupSyns": []})
    f = next((t for t in it.get("tags", []) if t.startswith("f:")), None)
    head = it.get("defHeadword")
    return {"headword": head.lower() if head else None, "defs": defs, "freq": float(f[2:]) if f else None}


def dict_entries(w: str):
    r = _get_json(API_DICT + urllib.parse.quote(w))
    if not isinstance(r, list) or not r:
        return None
    phonetic = ""
    senses = []
    for en in r:
        if not phonetic:
            phonetic = en.get("phonetic") or next((p.get("text") for p in en.get("phonetics", []) if p.get("text")), "") or ""
        for m in en.get("meanings", []):
            for d in m.get("definitions", []):
                senses.append({
                    "pos": m.get("partOfSpeech", ""),
                    "def": d.get("definition", ""),
                    "example": d.get("example", "") or "",
                    "synonyms": d.get("synonyms", []) or [],
                    "groupSyns": m.get("synonyms", []) or [],
                    "headword": en.get("word", w),
                })
    return {"phonetic": phonetic, "senses": senses[:40]} if senses else None


def first_dict(cands: list[str]):
    futs = [_pool.submit(dict_entries, c) for c in cands]
    for c, f in zip(cands, futs):
        d = f.result()
        if d:
            return c, d
    return None


def _dm_list(r):
    if not isinstance(r, list):
        return []
    scores = sorted(x.get("score", 0) for x in r)
    median = scores[len(scores) // 2] if scores else 0
    out = []
    for x in r:
        w = x.get("word")
        if not w or len(w.split(" ")) > 2:
            continue
        tags = x.get("tags", []) or []
        out.append({
            "word": w,
            "syn": "syn" in tags,
            "boosted": x.get("score", 0) > median * 1.5,
            "pos": [POS_NAME[t] for t in tags if t in POS_NAME],
        })
    return out


def context_synonyms(lemma: str, ctx: dict):
    url = f"{API_DM}?ml={urllib.parse.quote(lemma)}&md=p&max=40"
    if ctx.get("left"):
        url += "&lc=" + urllib.parse.quote(ctx["left"].lower())
    if ctx.get("right"):
        url += "&rc=" + urllib.parse.quote(ctx["right"].lower())
    topics = []
    for w in re.findall(r"[a-z]{4,}", (ctx.get("sentence") or "").lower()):
        if w not in STOP and w != lemma and w not in topics:
            topics.append(w)
    if topics:
        url += "&topics=" + urllib.parse.quote(",".join(topics[:5]))
    return _dm_list(_get_json(url))


def words_for_meaning(definition: str):
    q = re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", definition)).strip()[:120]
    if not q:
        return []
    return _dm_list(_get_json(f"{API_DM}?ml={urllib.parse.quote(q)}&md=p&max=25"))


def synonyms_inside_definition(definition: str):
    out = []
    for seg in re.split(r"[,;:.]", re.sub(r"\([^)]*\)", " ", definition)):
        seg = seg.strip().lower()
        seg = re.sub(r"^(or|and)\s+", "", seg)
        seg = re.sub(r"^(to|a|an|the)\s+", "", seg)
        seg = re.sub(r"^(very|extremely|highly|quite)\s+", "", seg)
        if re.fullmatch(r"[a-z][a-z-]{2,}", seg) and seg not in STOP:
            out.append(seg)
    return out


# ---------------------------------------------------------------- lookup

_cache: "OrderedDict[str, dict]" = OrderedDict()
_cache_lock = threading.Lock()


def lookup(raw_word: str, ctx: dict | None = None, phrases: bool = False) -> dict:
    """Meaning of `raw_word` (a word or a short phrase) as used in ctx = {sentence, left, right}.
    phrases=True: if the word is part of a phrase in the sentence ("give up"), explain the phrase."""
    ctx = ctx or {}
    word = re.sub(r"\s+", " ", re.sub(r"^[^A-Za-z]+|[^A-Za-z]+$", "", (raw_word or "").strip()))
    if not word or len(word) > 60:
        return {"error": "Not a word"}
    key = "|".join([word.lower(), (ctx.get("left") or "").lower(), (ctx.get("right") or "").lower(),
                    str(len(ctx.get("sentence") or "")), str(phrases)])
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    res = None
    if offline.available():
        try:
            res = offline.lookup_in_context(word, ctx) if phrases and " " not in word else offline.lookup(word, ctx)
        except Exception:
            res = None
    if res is None:
        try:
            res = _do_lookup(word, ctx)
        except Exception as e:  # network down etc.
            res = {"error": f"Lookup failed: {e}"}
        if offline.available() and not res.get("error"):
            res["freq"] = offline.frequency(word)
    if not res.get("error"):
        with _cache_lock:
            _cache[key] = res
            while len(_cache) > 800:
                _cache.popitem(last=False)
    return res


def _do_lookup(word: str, ctx: dict) -> dict:
    lower = re.sub(r"[’']s$", "", word.lower())
    inflected = bool(re.search(r"(ing|ed|ies|es|s)$", lower)) and len(lower) > 4
    f_dm = _pool.submit(datamuse_info, lower)
    f_self = _pool.submit(dict_entries, lower)
    f_guess = _pool.submit(first_dict, guess_lemmas(lower)[:3]) if re.search(r"(ing|ed)$", lower) else None
    dm, dict_self = f_dm.result(), f_self.result()
    guessed = f_guess.result() if f_guess else None

    lemma = (dm and dm["headword"]) or (guessed and guessed[0]) or lower
    f_syn = _pool.submit(context_synonyms, lemma, ctx)

    dict_lemma = guessed[1] if guessed and guessed[0] == lemma else None
    if not dict_lemma and lemma != lower:
        dict_lemma = dict_entries(lemma)
    if not dict_self and not dict_lemma and inflected:
        g = first_dict(guess_lemmas(lower)[:3])
        if g:
            lemma, dict_lemma = g

    senses = []
    if dict_self:
        senses += dict_self["senses"]
    if dict_lemma:
        senses += dict_lemma["senses"]
    phonetic = (dict_self and dict_self["phonetic"]) or (dict_lemma and dict_lemma["phonetic"]) or ""
    if dm and dm["defs"]:
        have = {s["pos"] for s in senses}
        senses += [d for d in dm["defs"] if d["pos"] not in have]

    ctx_syns = f_syn.result()
    freq = dm["freq"] if dm else None
    if not senses:
        return {"word": word, "lemma": lemma, "notFound": True, "freq": freq,
                "synonyms": [s["word"] for s in ctx_syns if s["syn"]][:8]}

    # ---- choose the sense that fits the sentence ----
    pos_g = guess_pos(lower, ctx)
    ctx_tokens = {t for t in tokens(ctx.get("sentence", "")) if t not in (stem(lower), stem(lemma))}
    votes = [s["word"].lower() for s in ctx_syns if s["boosted"]][:8]
    pos_rank: dict = {}
    best_i, best_score = 0, -1e9
    for i, s in enumerate(senses):
        r = pos_rank[s["pos"]] = pos_rank.get(s["pos"], -1) + 1
        score = pos_g.get(s["pos"], 0) * 2
        bag = set(tokens(f"{s['def']} {s['example']} {' '.join(s.get('synonyms') or [])}"))
        lesk = 1.6 / max(1.0, math.sqrt(len(bag) / 8))
        score += lesk * sum(1 for t in ctx_tokens if t in bag)
        ssyn = {x.lower() for x in s.get("synonyms") or []}
        for rank, w in enumerate(votes):
            if w in ssyn or stem(w) in bag:
                score += 0.6 * (1 - rank / 10)
        score += 1 / (i + 1) + 0.8 / (r + 1)  # dictionaries list common senses first
        if (s.get("headword") or "").lower() == lower:
            score += 0.2
        if re.search(r"\b(obsolete|archaic|dated|rare|slang|vulgar|dialect(al)?|scientology|heraldry|nautical)\b", s["def"], re.I):
            score -= 1.2
        if score > best_score:
            best_i, best_score = i, score
    best = senses[best_i]

    # ---- synonyms for THIS meaning ----
    reverse = words_for_meaning(best["def"])
    def_stems = set(tokens(best["def"]))
    out: list[str] = []
    seen: set = set()
    used = {stem(lower), stem(lemma)}

    def add(w):
        k = str(w or "").lower().strip()
        if not k or k in seen or len(out) >= 8 or k in STOP or k in (lower, lemma) or stem(k) in used:
            return
        if " " not in k and len(k) < 9 and (edit_distance(k, lower) <= 2 or edit_distance(k, lemma) <= 2):
            return
        seen.add(k)
        used.add(stem(k))
        out.append(k)

    def pos_ok(s):
        return not s["pos"] or not best["pos"] or best["pos"] in s["pos"]

    syn_set = {s["word"].lower() for s in ctx_syns if s["syn"]}
    same_pos = sum(1 for s in senses if s["pos"] == best["pos"])
    for w in best.get("synonyms") or []:
        add(w)
    for w in synonyms_inside_definition(best["def"]):
        add(w)
    for s in reverse:
        if s["word"].lower() in syn_set:
            add(s["word"])
    if same_pos <= 3:
        for s in ctx_syns:
            if s["syn"] and pos_ok(s):
                add(s["word"])
    if len(out) < 3:
        for s in [s for s in reverse if s["pos"] and best["pos"] in s["pos"] and stem(s["word"]) not in def_stems and " " not in s["word"]][:2]:
            add(s["word"])
    if len(out) < 4:
        for w in best.get("groupSyns") or []:
            add(w)
    if len(out) < 3:
        for s in ctx_syns:
            if s["syn"] and pos_ok(s):
                add(s["word"])

    others, seen_defs = [], {best["def"]}
    for s in senses:
        if s["def"] in seen_defs or len(others) >= 6:
            continue
        seen_defs.add(s["def"])
        others.append({"pos": s["pos"], "def": s["def"]})

    return {
        "word": word, "lemma": lemma, "phonetic": phonetic, "pos": best["pos"], "freq": freq,
        "best": {"def": best["def"], "example": best.get("example", "")},
        "others": others, "synonyms": out,
    }


def is_everyday(res: dict, limit: float = RARE_MAX) -> bool:
    f = res.get("freq")
    return f is not None and f > limit


# ---------------------------------------------------------------- text helpers shared by the UI

WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’-]*[A-Za-z]|[A-Za-z]")


def sentence_around(text: str, offset: int) -> tuple[str, int]:
    lim = 600
    offset = max(0, min(offset, len(text)))
    s = e = offset
    min_s, max_e = max(0, offset - lim), min(len(text), offset + lim)
    while s > min_s:
        c = text[s - 1]
        if c == "\n":
            break
        if c.isspace() and s >= 2 and text[s - 2] in ".!?":
            break
        s -= 1
    while e < max_e:
        c = text[e]
        if c == "\n":
            break
        if c in ".!?" and (e + 1 >= len(text) or text[e + 1].isspace()):
            e += 1
            break
        e += 1
    while s < e and text[s].isspace():
        s += 1
    return text[s:e], s


def ctx_for(sentence: str, local_idx: int) -> dict:
    words = list(WORD_RE.finditer(sentence))
    trimmed = re.sub(r"\s+", " ", sentence).strip()[:400]
    i = next((k for k, m in enumerate(words) if m.start() <= local_idx < m.end()), -1)
    if i < 0:
        i = next((k for k, m in enumerate(words) if m.start() >= local_idx), -1)
    if i < 0:
        return {"sentence": trimmed}
    return {"sentence": trimmed, "left": words[i - 1].group() if i > 0 else "",
            "right": words[i + 1].group() if i + 1 < len(words) else ""}


def inflect_like(orig: str, lemma: str, syn: str) -> str:
    """Put a synonym in the same form as the original word (running + sprint -> sprinting)."""
    out = syn
    o, l = orig.lower(), (lemma or orig).lower()

    def dbl(w):
        return w + w[-1] if re.fullmatch(r"[^aeiou]*[aeiou][bdgklmnprt]", w) else w

    if o != l and " " not in syn:
        if o.endswith("ing") and not syn.endswith("ing"):
            out = syn[:-1] + "ing" if re.search(r"[^e]e$", syn) else dbl(syn) + "ing"
        elif o.endswith("ed") and not syn.endswith("ed"):
            out = syn + "d" if syn.endswith("e") else (syn[:-1] + "ied" if re.search(r"[^aeiou]y$", syn) else dbl(syn) + "ed")
        elif o.endswith("s") and not syn.endswith("s"):
            out = syn + "es" if re.search(r"(s|sh|ch|x|z)$", syn) else (syn[:-1] + "ies" if re.search(r"[^aeiou]y$", syn) else syn + "s")
    if orig[:1].isupper():
        out = out[:1].upper() + out[1:]
    if orig.isupper() and len(orig) > 1:
        out = out.upper()
    return out
