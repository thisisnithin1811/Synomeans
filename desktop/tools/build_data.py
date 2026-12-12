"""Builds the offline data that Synomeans ships with (run once by the developer, not by users).

Creates, in synomeans/data/:
  lexicon.sqlite   WordNet 3.0 senses, definitions, examples and synonyms, plus word frequencies
  tagger.json.gz   part-of-speech tagger weights (NLTK averaged perceptron)
  model/           small sentence-embedding model (all-MiniLM-L6-v2, int8 ONNX) + vocab

Needs (dev machine only):  pip install nltk wordfreq
  python tools/build_data.py
"""
from __future__ import annotations

import gzip
import json
import shutil
import sqlite3
import sys
import urllib.request
from pathlib import Path

import nltk
from nltk.corpus import wordnet as wn
from wordfreq import top_n_list, zipf_frequency

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "synomeans" / "data"
MODEL_URL = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/main/"
MODEL_FILES = {"onnx/model_qint8_avx512_vnni.onnx": "model.onnx", "vocab.txt": "vocab.txt"}


def name(lemma) -> str:
    return lemma.name().replace("_", " ")


def build_lexicon(path: Path):
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE synset(id INTEGER PRIMARY KEY, pos TEXT, def TEXT, examples TEXT, words TEXT, related TEXT);
        CREATE TABLE sense(lemma TEXT, pos TEXT, synset INTEGER, rank INTEGER, count INTEGER);
        CREATE TABLE exc(pos TEXT, form TEXT, base TEXT);
        CREATE TABLE freq(word TEXT PRIMARY KEY, f REAL) WITHOUT ROWID;
    """)
    ids = {}
    rows = []
    for i, syn in enumerate(wn.all_synsets()):
        ids[syn.name()] = i
        pos = "a" if syn.pos() == "s" else syn.pos()
        # extra words that can stand in for this meaning: close ones first (similar adjectives, verb
        # groups, "see also"), then broader and more specific words (slope, riverbank for "bank")
        close, wider = [], []
        for r in syn.similar_tos() + syn.verb_groups() + syn.also_sees():
            close += [name(l) for l in r.lemmas()[:3]]
        for r in syn.hypernyms()[:2]:
            wider += [name(l) for l in r.lemmas()[:3]]
        for r in syn.hyponyms()[:12]:
            wider += [name(l) for l in r.lemmas()[:2]]
        mine = {name(l).lower() for l in syn.lemmas()}
        related = [w for w in dict.fromkeys(close + ["|"] + wider) if w.lower() not in mine]
        rows.append((i, pos, syn.definition(), json.dumps(syn.examples()), json.dumps([name(l) for l in syn.lemmas()]),
                     json.dumps(related[:30])))
    db.executemany("INSERT INTO synset VALUES (?,?,?,?,?,?)", rows)

    senses = []
    for pos in ("n", "v", "a", "r"):
        for lemma in wn.all_lemma_names(pos):
            syns = wn.synsets(lemma, pos)  # in WordNet's sense order (most common first)
            for rank, syn in enumerate(syns):
                cnt = sum(l.count() for l in syn.lemmas() if l.name().lower() == lemma)
                senses.append((lemma.replace("_", " "), pos, ids[syn.name()], rank, cnt))
    db.executemany("INSERT INTO sense VALUES (?,?,?,?,?)", senses)
    db.execute("CREATE INDEX sense_lemma ON sense(lemma)")

    exc = []
    for pos, m in wn._exception_map.items():
        for form, bases in m.items():
            for b in bases:
                exc.append(("a" if pos == "s" else pos, form, b))
    db.executemany("INSERT INTO exc VALUES (?,?,?)", list(dict.fromkeys(exc)))
    db.execute("CREATE INDEX exc_form ON exc(form)")

    # occurrences per million words (same scale Datamuse used: zipf 3 = 1 per million)
    words = top_n_list("en", 150000)
    db.executemany("INSERT OR IGNORE INTO freq VALUES (?,?)",
                   [(w, round(10 ** (zipf_frequency(w, "en") - 3), 4)) for w in words if w.isascii()])
    db.commit()
    db.execute("VACUUM")
    db.close()
    print(f"lexicon: {len(rows)} meanings, {len(senses)} word senses, {path.stat().st_size / 1e6:.1f} MB")


def build_tagger(path: Path):
    d = Path(nltk.data.find("taggers/averaged_perceptron_tagger_eng/"))
    data = {k: json.loads((d / f"averaged_perceptron_tagger_eng.{k}.json").read_text("utf-8"))
            for k in ("weights", "tagdict", "classes")}
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    print(f"tagger: {path.stat().st_size / 1e6:.1f} MB")


def fetch_model(folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    for src, dst in MODEL_FILES.items():
        target = folder / dst
        if not target.exists():
            with urllib.request.urlopen(MODEL_URL + src) as r, open(target, "wb") as f:
                shutil.copyfileobj(r, f)
    print(f"model: {sum(p.stat().st_size for p in folder.iterdir()) / 1e6:.1f} MB")


def main():
    for pkg in ("wordnet", "averaged_perceptron_tagger_eng"):
        nltk.download(pkg, quiet=True)
    OUT.mkdir(parents=True, exist_ok=True)
    build_lexicon(OUT / "lexicon.sqlite")
    build_tagger(OUT / "tagger.json.gz")
    fetch_model(OUT / "model")


if __name__ == "__main__":
    sys.exit(main())
