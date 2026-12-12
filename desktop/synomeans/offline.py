"""Offline word lookup: WordNet meanings, picked to fit the sentence by a small on-device model.

Everything runs on this PC (no network), typically in 5-30 ms per word:
  1. find the word's dictionary forms (running -> run) and all their meanings in WordNet
  2. tag the sentence to see if the word is used as a noun, verb, adjective or adverb
  3. compare the sentence with each meaning using a small sentence-embedding model
     (all-MiniLM-L6-v2, int8), combined with how common each meaning is
Data files are built by tools/build_data.py.
"""
from __future__ import annotations

import gzip
import json
import math
import re
import sqlite3
import threading
import unicodedata
from collections import OrderedDict, defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
POS_NAME = {"n": "noun", "v": "verb", "a": "adjective", "r": "adverb"}
SUBST = {
    "n": [("s", ""), ("ses", "s"), ("ves", "f"), ("xes", "x"), ("zes", "z"), ("ches", "ch"), ("shes", "sh"),
          ("men", "man"), ("ies", "y")],
    "v": [("s", ""), ("ies", "y"), ("es", "e"), ("es", ""), ("ed", "e"), ("ed", ""), ("ing", "e"), ("ing", "")],
    "a": [("er", ""), ("est", ""), ("er", "e"), ("est", "e")],
    "r": [],
}
TAG_POS = {"N": "n", "V": "v", "J": "a", "R": "r"}

# How much each signal counts when choosing a meaning (tuned on a test set of ambiguous sentences).
W_PRIOR = 0.05   # meanings used more often in real text
W_RANK = 0.02    # WordNet lists the most common meanings first
W_POS = 0.2      # the meaning's part of speech matches the sentence
MAX_SENSES = 40  # meanings compared per word (very common verbs like "run" have 40+)

_local = threading.local()
_lock = threading.Lock()


def available() -> bool:
    return (DATA / "lexicon.sqlite").exists()


def db() -> sqlite3.Connection:
    con = getattr(_local, "db", None)
    if con is None:
        uri = (DATA / "lexicon.sqlite").resolve().as_uri() + "?mode=ro&immutable=1"
        con = _local.db = sqlite3.connect(uri, uri=True, check_same_thread=False)
    return con


# ---------------------------------------------------------------- word forms

def _variants(word: str, pos: str) -> list[str]:
    rows = db().execute("SELECT base FROM exc WHERE form=? AND pos=?", (word, pos)).fetchall()
    return [word] + ([r[0] for r in rows] if rows else
                     [word[: -len(old)] + new for old, new in SUBST[pos] if word.endswith(old)])


def base_forms(word: str, pos: str) -> list[str]:
    """Dictionary forms of `word` for one part of speech (WordNet's morphy).
    Phrases too: "gave up" -> "give up", "ice creams" -> "ice cream"."""
    word = re.sub(r"\s+", " ", word.strip())
    if " " in word:
        first, rest = word.split(" ", 1)
        head, last = word.rsplit(" ", 1)
        forms = [word] + [f"{v} {rest}" for v in _variants(first, pos)] + [f"{head} {v}" for v in _variants(last, pos)]
    else:
        forms = _variants(word, pos)
    out = []
    for f in dict.fromkeys(forms):
        if f and db().execute("SELECT 1 FROM sense WHERE lemma=? AND pos=? LIMIT 1", (f, pos)).fetchone():
            out.append(f)
    return out


def frequency(word: str) -> float | None:
    """Occurrences per million words of English, or None if the word is very rare."""
    r = db().execute("SELECT f FROM freq WHERE word=?", (word.lower(),)).fetchone()
    return r[0] if r else None


# ---------------------------------------------------------------- part-of-speech tagger

class Tagger:
    """NLTK's averaged-perceptron tagger, re-implemented so no NLTK install is needed."""

    START, END = ["-START-", "-START2-"], ["-END-", "-END2-"]

    def __init__(self, path: Path):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            d = json.load(f)
        self.weights, self.tagdict, self.classes = d["weights"], d["tagdict"], d["classes"]

    @staticmethod
    def _norm(w: str) -> str:
        if "-" in w and w[0] != "-":
            return "!HYPHEN"
        if w.isdigit() and len(w) == 4:
            return "!YEAR"
        if w and w[0].isdigit():
            return "!DIGITS"
        return w.lower()

    def tag(self, words: list[str]) -> list[str]:
        prev, prev2 = self.START
        ctx = self.START + [self._norm(w) for w in words] + self.END
        out = []
        for i, w in enumerate(words):
            t = self.tagdict.get(w)
            if not t:
                j = i + 2
                feats = ["bias", "i suffix " + w[-3:], "i pref1 " + (w[0] if w else ""), "i-1 tag " + prev,
                         "i-2 tag " + prev2, f"i tag+i-2 tag {prev} {prev2}", "i word " + ctx[j],
                         f"i-1 tag+i word {prev} {ctx[j]}", "i-1 word " + ctx[j - 1], "i-1 suffix " + ctx[j - 1][-3:],
                         "i-2 word " + ctx[j - 2], "i+1 word " + ctx[j + 1], "i+1 suffix " + ctx[j + 1][-3:],
                         "i+2 word " + ctx[j + 2]]
                scores = defaultdict(float)
                for f in feats:
                    for label, wt in (self.weights.get(f) or {}).items():
                        scores[label] += wt
                t = max(self.classes, key=lambda c: (scores[c], c))
            out.append(t)
            prev2, prev = prev, t
        return out


TOKEN_RE = re.compile(r"[A-Za-z]+(?=n't\b)|n't\b|'[A-Za-z]+|[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*|[^\sA-Za-z0-9]")


def word_pos(word: str, ctx: dict) -> str | None:
    """'n', 'v', 'a' or 'r' for how `word` is used in ctx['sentence'], or None if unsure."""
    words = TOKEN_RE.findall(ctx.get("sentence") or "")
    if not words:
        return None
    lw, left, right = word.lower(), (ctx.get("left") or "").lower(), (ctx.get("right") or "").lower()
    hits = [i for i, w in enumerate(words) if w.lower() == lw]
    if not hits:
        return None
    # pick the occurrence whose neighbours match the clicked one
    i = next((i for i in hits if (not left or (i > 0 and words[i - 1].lower() == left))
              and (not right or (i + 1 < len(words) and words[i + 1].lower() == right))), hits[0])
    return TAG_POS.get(tagger().tag(words)[i][:1])


# ---------------------------------------------------------------- sentence-embedding model

class Encoder:
    """BERT-style encoder on onnxruntime, with a pure-Python WordPiece tokenizer."""

    def __init__(self, folder: Path):
        import numpy as np
        import onnxruntime as ort
        self.np = np
        self.vocab = {w.rstrip("\n"): i for i, w in enumerate(open(folder / "vocab.txt", encoding="utf-8"))}
        so = ort.SessionOptions()
        so.intra_op_num_threads = 2
        so.inter_op_num_threads = 1
        self.sess = ort.InferenceSession(str(folder / "model.onnx"), so, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.sess.get_inputs()}
        self.cls, self.sep, self.unk = self.vocab["[CLS]"], self.vocab["[SEP]"], self.vocab["[UNK]"]
        self._pieces: dict = {}

    def _wordpiece(self, w: str) -> list[int]:
        got = self._pieces.get(w)
        if got is None:
            got, start = [], 0
            while start < len(w):
                end = len(w)
                while end > start and (w[start:end] if start == 0 else "##" + w[start:end]) not in self.vocab:
                    end -= 1
                if end == start:
                    got = [self.unk]
                    break
                got.append(self.vocab[w[start:end] if start == 0 else "##" + w[start:end]])
                start = end
            if len(self._pieces) < 50000:
                self._pieces[w] = got
        return got

    def _ids(self, text: str) -> list[int]:
        text = unicodedata.normalize("NFD", text.lower())
        text = "".join(c for c in text if unicodedata.category(c) != "Mn")
        ids = [self.cls]
        for w in re.findall(r"\w+|[^\w\s]", text):
            ids += self._wordpiece(w)
        return ids[:127] + [self.sep]

    def embed(self, texts: list[str]):
        np = self.np
        toks = [self._ids(t) for t in texts]
        n = max(len(t) for t in toks)
        ids = np.zeros((len(toks), n), np.int64)
        mask = np.zeros_like(ids)
        for i, t in enumerate(toks):
            ids[i, :len(t)] = t
            mask[i, :len(t)] = 1
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        hidden = self.sess.run(None, feed)[0]
        v = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
        return v / np.linalg.norm(v, axis=1, keepdims=True)


_tagger: Tagger | None = None
_encoder: Encoder | None = None
_encoder_failed = False


def tagger() -> Tagger:
    global _tagger
    if _tagger is None:
        with _lock:
            if _tagger is None:
                _tagger = Tagger(DATA / "tagger.json.gz")
    return _tagger


def encoder() -> Encoder | None:
    """The embedding model, or None if it can't load (then meanings are picked by frequency and grammar)."""
    global _encoder, _encoder_failed
    if _encoder is None and not _encoder_failed:
        with _lock:
            if _encoder is None and not _encoder_failed:
                try:
                    _encoder = Encoder(DATA / "model")
                except Exception:
                    _encoder_failed = True
    return _encoder


def warm_up():
    """Load everything once in the background so the first look-up is instant."""
    if available():
        tagger()
        enc = encoder()
        if enc:
            enc.embed(["warm up"])
        lookup("bank", {"sentence": "We sat on the bank of the river.", "left": "the", "right": "of"})


_vec_cache: "OrderedDict[str, object]" = OrderedDict()
_vec_lock = threading.Lock()


def _vectors(enc: Encoder, texts: list[str]):
    with _vec_lock:
        need = [t for t in dict.fromkeys(texts) if t not in _vec_cache]
    if need:
        vecs = []
        for i in range(0, len(need), 32):
            vecs.extend(enc.embed(need[i:i + 32]))
        with _vec_lock:
            for t, v in zip(need, vecs):
                _vec_cache[t] = v
            while len(_vec_cache) > 20000:
                _vec_cache.popitem(last=False)
    with _vec_lock:
        return [_vec_cache[t] for t in texts]


# ---------------------------------------------------------------- lookup

def _senses(word: str) -> list[dict]:
    out, seen = [], set()
    for pos in ("n", "v", "a", "r"):
        for base in base_forms(word, pos):
            rows = db().execute(
                "SELECT s.synset, s.rank, s.count, y.def, y.examples, y.words, y.related FROM sense s "
                "JOIN synset y ON y.id = s.synset WHERE s.lemma=? AND s.pos=? ORDER BY s.rank", (base, pos)).fetchall()
            for sid, rank, count, d, ex, words, related in rows:
                if sid in seen:
                    continue
                seen.add(sid)
                out.append({"id": sid, "pos": pos, "base": base, "rank": rank, "count": count, "def": d,
                            "examples": json.loads(ex), "words": json.loads(words), "related": json.loads(related)})
    return out


def _fit(enc: Encoder, word: str, sentence: str, cands: list[str]) -> list[float]:
    """How well each candidate keeps the sentence's meaning when it replaces `word`."""
    pat = re.compile(rf"\b{re.escape(word)}\b", re.I)
    vecs = _vectors(enc, [sentence] + [pat.sub(c, sentence, count=1) for c in cands])
    return [float(vecs[0] @ v) for v in vecs[1:]]


def _synonyms(best: dict, lower: str, base: str, word: str, ctx: dict, enc) -> list[str]:
    """Words for THIS meaning: other names for it, then close words, then (if still few)
    broader or more specific everyday words that still fit the sentence.
    "|" in `related` separates close from wider words."""
    close, wider = (best["related"] + ["|"])[: (best["related"] + ["|"]).index("|")], []
    if "|" in best["related"]:
        wider = best["related"][best["related"].index("|") + 1:]
    out, seen = [], {lower, base}

    def ok(w):
        k = w.lower()
        return k not in seen and len(k.split()) <= 2 and not k.startswith(base[:4] + " ")

    for w in best["words"] + close:
        if ok(w):
            seen.add(w.lower())
            out.append(w)
    if len(out) < 4:
        common = sorted((w for w in wider if ok(w) and " " not in w and (frequency(w) or 0) >= 1.0),
                        key=lambda w: -(frequency(w) or 0))[:10]
        if enc and common and ctx.get("sentence") and re.search(rf"\b{re.escape(word)}\b", ctx["sentence"], re.I):
            fit = _fit(enc, word, ctx["sentence"], out + common)
            close_fit, wide_fit = fit[:len(out)], fit[len(out):]
            bar = (max(close_fit) if close_fit else max(wide_fit)) - (0.05 if close_fit else 0.1)
            common = [w for w, f in sorted(zip(common, wide_fit), key=lambda x: -x[1]) if f >= bar]
        for w in common[: 4 - len(out) + 1]:
            seen.add(w.lower())
            out.append(w)
    return out[:8]


def _sentence_case(s: str) -> str:
    s = s.strip()
    return (s[:1].upper() + s[1:] + ("" if s.endswith((".", "!", "?", ")")) else ".")) if s else s


def lookup(word: str, ctx: dict | None = None) -> dict | None:
    """Meaning of `word` in ctx = {sentence, left, right}; None if WordNet doesn't know the word."""
    ctx = ctx or {}
    lower = re.sub(r"[’']s$", "", word.lower())
    senses = _senses(lower)
    if not senses:
        return None
    pos = word_pos(word, ctx) if ctx.get("sentence") else None

    # score every meaning: how common it is + grammar fit + (with a sentence) how well it fits the sentence
    for s in senses:
        s["score"] = W_PRIOR * math.log1p(s["count"]) + W_RANK / (s["rank"] + 1) + (W_POS if s["pos"] == pos else 0)
    if not ctx.get("sentence") and not pos:
        # no sentence: prefer the most-used part of speech, then its most common meaning
        by_pos = defaultdict(int)
        for s in senses:
            by_pos[s["pos"]] += s["count"] + (1 if s["rank"] == 0 else 0)
        top = max(by_pos, key=by_pos.get)
        for s in senses:
            s["score"] += W_POS if s["pos"] == top else 0
    ranked = sorted(senses, key=lambda s: -s["score"])
    enc = encoder() if ctx.get("sentence") else None  # also with one meaning: phrases compare by fit
    if enc:
        pool = ranked[:MAX_SENSES]
        texts = [f"{s['base']}: {s['def']}. " + " ".join(s["examples"][:2]) for s in pool]
        vecs = _vectors(enc, texts + [ctx["sentence"]])
        q = vecs[-1]
        for s, v in zip(pool, vecs[:-1]):
            s["sim"] = float(q @ v)
            s["score"] += s["sim"]
        ranked = sorted(pool, key=lambda s: -s["score"]) + ranked[MAX_SENSES:]
    best = ranked[0]
    base = best["base"]

    syns = _synonyms(best, lower, base, word, ctx, enc)

    example = next((e for e in best["examples"] if base in e.lower() or lower in e.lower()),
                   best["examples"][0] if best["examples"] else "")
    others, seen_defs = [], {best["def"]}
    for s in ranked[1:]:
        if len(others) >= 6:
            break
        if s["def"] not in seen_defs:
            seen_defs.add(s["def"])
            others.append({"pos": POS_NAME[s["pos"]], "def": _sentence_case(s["def"])})
    return {
        "word": word, "lemma": base, "baseForm": base, "phonetic": "", "pos": POS_NAME[best["pos"]],
        "freq": frequency(lower), "best": {"def": _sentence_case(best["def"]), "example": example},
        "others": others, "synonyms": syns, "offline": True, "fit": best.get("sim"),
    }


# ---------------------------------------------------------------- phrases ("give up", "ice cream")

def known(text: str) -> bool:
    """Is this word or phrase in the dictionary?"""
    return any(base_forms(text.lower(), pos) for pos in ("n", "v", "a", "r"))


def phrases_around(word: str, ctx: dict) -> list[str]:
    """Dictionary phrases that include the clicked word, e.g. clicking "up" in "I gave up smoking"
    finds "gave up". Longest first."""
    words = TOKEN_RE.findall(ctx.get("sentence") or "")
    lw, left, right = word.lower(), (ctx.get("left") or "").lower(), (ctx.get("right") or "").lower()
    hits = [i for i, w in enumerate(words) if w.lower() == lw]
    if not hits:
        return []
    i = next((i for i in hits if (not left or (i > 0 and words[i - 1].lower() == left))
              and (not right or (i + 1 < len(words) and words[i + 1].lower() == right))), hits[0])
    out = []
    for a, b in ((i - 1, i + 2), (i, i + 3), (i - 2, i + 1), (i - 1, i + 1), (i, i + 2)):
        if a < 0 or b > len(words):
            continue
        parts = words[a:b]
        if not all(re.fullmatch(r"[A-Za-z][A-Za-z'-]*", w) for w in parts):
            continue
        phrase = " ".join(parts)
        if phrase not in out and known(phrase):
            out.append(phrase)
    return out


PHRASE_EDGE = 0.05  # a phrase wins only if it fits the sentence clearly better than the single word


def lookup_in_context(word: str, ctx: dict) -> dict | None:
    """Like lookup(), but if the word is part of a phrase ("give up", "ice cream", "a lot") and the
    phrase's meaning fits the sentence clearly better, explain the phrase instead
    ("she looked up at the stars" stays "looked"; "look up a word" becomes "look up")."""
    single = lookup(word, ctx)
    if not ctx.get("sentence"):
        return single
    for phrase in phrases_around(word, ctx):
        res = lookup(phrase, ctx)
        if not res:
            continue
        if single is None or single.get("fit") is None or res.get("fit") is None \
                or res["fit"] >= single["fit"] + PHRASE_EDGE:
            res["phraseOf"] = word
            return res
    return single
