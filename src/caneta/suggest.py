"""Journal suggestion: which free journals publish texts like this one.

The list (data/journals/list.json) is built by scripts/update_journals.py from the DOAJ journal CSV. Each journal
carries a small word profile, made from the DOAJ record (title, keywords, subjects) and, when available, from the
articles it published. A manuscript is compared with every profile by TF-IDF cosine over normalised words:
data/journals/language.json brings Portuguese, Spanish and English spellings to one form (educação/educación/
education) and groups common words that differ (água/agua/water).

The web page (web/suggest.js) runs the same steps on the same two files; tests/test_page.py checks that both
give the same answer. The Qualis stratum is shown next to a journal and never changes its position."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from functools import lru_cache
from pathlib import Path

from .sections import fold

DATA = Path(__file__).parent / "data" / "journals"
LIST = DATA / "list.json"
LANGUAGE = DATA / "language.json"

MARKUP = re.compile(
    r"\\[pt]?cite[pt]?\*?(\[[^\]]*\])*\{[^}]*\}"  # LaTeX citations
    r"|\\(?:eq)?ref\{[^}]*\}|\\label\{[^}]*\}"     # cross-references and labels
    r"|\[@[^\]]*\]|@[\w:.-]+"                       # pandoc citations
    r"|\{[^{}]*=[^{}]*\}|\(#[^)]*\)"                # pandoc attributes and anchors
    r"|https?://\S+|\$[^$]*\$|<[^<>]*>",            # URLs, math and tags
    re.ASCII)

HYPHENATED = re.compile(r"([^\W\d_])-[ \t]*\r?\n[ \t]*([^\W\d_])")  # "educa-↵ção", as copied from a PDF
WORD = re.compile(r"[^\W\d_]+")

# Status of "free to publish", from strongest to weakest evidence
DOAJ, JOURNAL, UNCONFIRMED, CHARGES = "doaj", "journal", "unconfirmed", "charges"


class Language:
    """Turns text into normalised terms, following language.json."""

    def __init__(self, data: dict):
        self.stop = set((data["stop"] + " " + data["general"]).split())
        self.spelling = [(re.compile(a), b.replace("$1", r"\1")) for a, b in data["spelling"]]
        self.suffixes = data["suffixes"].split()
        self.groups: dict[str, str] = {}
        stems: dict[str, set[str]] = {}
        for line in data["groups"]:
            words = line.split()
            name = "=" + words[0]
            for w in words:
                self.groups.setdefault(w, name)
                stems.setdefault(self.stem(w), set()).add(name)
        self.group_stems = {s: next(iter(n)) for s, n in stems.items() if len(n) == 1 and len(s) >= 6}

    def stem(self, word: str) -> str:
        for rx, to in self.spelling:
            word = rx.sub(to, word)
        for s in self.suffixes:
            if word.endswith(s) and len(word) - len(s) >= 4:
                word = word[:-len(s)]
                break
        while len(word) > 5 and word[-1] in "aeious":
            word = word[:-1]
        return word

    @lru_cache(maxsize=200_000)  # noqa: B019 - one instance lives as long as the program
    def term(self, word: str) -> str:
        if word in self.groups:
            return self.groups[word]
        s = self.stem(word)
        return self.group_stems.get(s, s)

    def terms(self, text: str) -> list[tuple[str, str]]:
        """(term, word as the author typed it) for each word that says something about the subject."""
        text = unicodedata.normalize("NFC", HYPHENATED.sub(r"\1\2", MARKUP.sub(" ", text or "")))
        out = []
        for typed in WORD.findall(text):
            w = fold(typed)
            if len(w) >= 3 and w.isascii() and w not in self.stop:
                out.append((self.term(w), typed if typed[1:] != typed[1:].lower() else typed.lower()))
        return out


@lru_cache(maxsize=1)
def language() -> Language:
    return Language(json.loads(LANGUAGE.read_text(encoding="utf-8")))


def weigh(counts: Counter, idf: dict[str, float]) -> dict[str, float]:
    """L2-normalised TF-IDF vector; terms no journal uses are left out."""
    v = {t: (1 + math.log(c)) * idf[t] for t, c in counts.items() if t in idf}
    norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {t: x / norm for t, x in v.items()}


class Index:
    """The journal list plus an inverted index over the profiles."""

    def __init__(self, data: dict, lang: Language | None = None):
        self.lang = lang or language()
        self.meta = data["meta"]
        self.journals = data["journals"]
        self.vocab = data["terms"]
        self.idf = {t: x / 100 for t, x in zip(self.vocab, data["idf"], strict=True)}
        self.postings: dict[str, list[tuple[int, float]]] = {}
        for j, row in enumerate(self.journals):
            p = row["profile"]
            norm = math.sqrt(sum(w * w for w in p[1::2])) or 1.0
            for i, w in zip(p[::2], p[1::2], strict=True):
                self.postings.setdefault(self.vocab[i], []).append((j, w / norm))

    def similarities(self, text: str) -> tuple[dict[int, float], dict[int, dict[str, float]], dict[str, str]]:
        found = self.lang.terms(text)
        words: dict[str, str] = {}
        for t, w in found:
            words.setdefault(t, w)
        q = weigh(Counter(t for t, _ in found), self.idf)
        sims: dict[int, float] = {}
        shared: dict[int, dict[str, float]] = {}
        for t in sorted(q):
            for j, w in self.postings.get(t, ()):
                sims[j] = sims.get(j, 0.0) + q[t] * w
                shared.setdefault(j, {})[t] = q[t] * w
        return sims, shared, words

    def suggest(self, text: str, k: int = 5, accept=lambda row: True) -> dict:
        """{"level": "good"|"weak"|"none"|"short", "results": [...]}.

        Levels come from the thresholds in the list's metadata, measured with real abstracts. "none" means that
        nothing came close: the results are then empty, because a wrong journal costs the author months."""
        sims, shared, words = self.similarities(text)
        if len(words) < self.meta["min_terms"]:
            return {"level": "short", "results": []}
        weak, good = self.meta["thresholds"]["weak"], self.meta["thresholds"]["good"]
        rows = []
        for j, s in sims.items():
            row = self.journals[j]
            if row["status"] == CHARGES or not accept(row) or len(shared[j]) < 2 or s < weak:
                continue
            top = sorted(shared[j].items(), key=lambda x: (-x[1], x[0]))[:6]
            rows.append({**row, "similarity": round(s, 4), "words": [words[t] for t, _ in top]})
        rows.sort(key=lambda r: (-r["similarity"], r["id"]))
        rows = rows[:k]
        level = "none" if not rows else "good" if rows[0]["similarity"] >= good else "weak"
        return {"level": level, "results": rows}


@lru_cache(maxsize=1)
def index() -> Index:
    return Index(json.loads(LIST.read_text(encoding="utf-8")))
