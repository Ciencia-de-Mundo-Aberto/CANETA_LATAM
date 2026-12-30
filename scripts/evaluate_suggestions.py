"""Measure how often the suggestion finds the journal that really published an article.

    uv run python scripts/evaluate_suggestions.py --tests abstracts.jsonl --articles articles.jsonl \
        --csv doaj.csv --csv-date 2026-12-30 [--models small|all] [--json result.json]

Each test abstract goes in without its journal's name; the answer is right when the journal that published it is
among the first 1, 3 or 5. That is a hard measure: other journals of the field would also be good choices, so
"same subject" (first Library of Congress class) is reported next to it.

Ways compared, on the same list and the same abstracts:
  before      words against the 118 curated journals, as in version 0.1.11 (first five letters + Qualis bonus)
  record      new word comparison, journals described only by their DOAJ record
  articles    new word comparison, journals described by the articles they published
  <model>     closeness of meaning with a small model (centre of the articles' vectors), and
  <model>+w   the same mixed with the words
Models need extra packages, installed only where the measure runs: pip install sentence-transformers model2vec"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_journals as uj  # noqa: E402

from caneta import suggest  # noqa: E402

MODELS = {  # name: (loader, prefix for the text of the author, prefix for the articles, approximate int8 size in MB)
    "intfloat/multilingual-e5-small": ("st", "query: ", "passage: ", 118),
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2": ("st", "", "", 118),
    "minishlab/potion-multilingual-128M": ("m2v", "", "", 128),
}


# ------------------------------------------------------------------ the matching of version 0.1.11, kept as it was
QUALIS_BOOST = {"A1": 0.12, "A2": 0.10, "A3": 0.08, "A4": 0.06, "B1": 0.04, "B2": 0.03, "B3": 0.02, "B4": 0.01}


def before(curated: list[dict]):
    from caneta.journals import tokens

    def doc(r: dict) -> Counter:
        return Counter(tokens(" ".join([r["escopo"], r["temas_principais"], r["subarea"], r["journal"],
                                        r["qualis_area_mae"]])))

    docs = [doc(r) for r in curated]
    df = Counter(t for d in docs for t in d)
    idf = {t: math.log((1 + len(docs)) / (1 + c)) + 1 for t, c in df.items()}
    vecs = [suggest.weigh(d, idf) for d in docs]

    def rank(text: str) -> list[str]:
        q = suggest.weigh(Counter(tokens(text)), idf)
        scored = []
        for r, v in zip(curated, vecs, strict=True):
            common = q.keys() & v.keys()
            sim = sum(q[t] * v[t] for t in common) * (0.4 if len(common) == 1 else 1)
            cited = float(r["citacoes_2anos_openalex"] or 0) if re.match(r"^[\d.]+$", r["citacoes_2anos_openalex"] or "") else 0
            if sim > 0:
                bonus = (QUALIS_BOOST.get(r["qualis_estrato"], 0) + min(cited, 3) * 0.01) * (len(common) >= 2)
                scored.append((-(sim + bonus), uj.issns(r["issn"])))
        scored.sort(key=lambda x: x[0])
        return [i for _, i in scored[:20]]
    return rank


# ------------------------------------------------------------------ measures
def measure(name: str, ranked: list[list], tests: list[dict], issn_of: dict[str, list[str]],
            area_of: dict[str, str]) -> dict:
    """ranked[i] = lists of ISSNs, best first."""
    pos = []
    for r, t in zip(ranked, tests, strict=True):
        truth = set(issn_of.get(t["journal_id"], [t["journal_id"]]))
        pos.append(next((k for k, i in enumerate(r, 1) if truth & set(i)), 0))

    def acc(idx: list[int], k: int) -> float:
        return round(100 * sum(1 <= pos[i] <= k for i in idx) / len(idx), 1) if idx else 0.0

    every = list(range(len(tests)))
    out = {"name": name, "n": len(tests), **{f"top{k}": acc(every, k) for k in (1, 3, 5, 10)}}
    out["subject_top1"] = round(100 * sum(bool(r) and area_of.get(r[0][0]) == t["area"]
                                          for r, t in zip(ranked, tests, strict=True)) / len(tests), 1)
    for field in ("language", "country", "area"):
        groups = Counter(t[field] for t in tests)
        out[field] = {g: {"n": n, "top5": acc([i for i in every if tests[i][field] == g], 5)}
                      for g, n in groups.most_common()}
    return out


def text_of(t: dict) -> str:
    return f"{t['title']}\n{t['abstract']}"


def model_vectors(name: str, texts: list[str], prefix: str):
    import numpy as np

    kind = MODELS[name][0]
    if kind == "m2v":
        from model2vec import StaticModel

        v = StaticModel.from_pretrained(name).encode(texts)
    else:
        from sentence_transformers import SentenceTransformer

        v = SentenceTransformer(name).encode([prefix + x for x in texts], batch_size=64, show_progress_bar=False)
    v = np.asarray(v, dtype="float32")
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tests", type=Path, required=True)
    p.add_argument("--articles", type=Path, required=True)
    p.add_argument("--csv", type=Path, required=True)
    p.add_argument("--csv-date", required=True)
    p.add_argument("--models", nargs="*", default=[], help="model names, or 'all'")
    p.add_argument("--model-articles", type=int, default=20, help="articles per journal embedded by the models")
    p.add_argument("--json", type=Path)
    a = p.parse_args(argv)

    tests = [json.loads(x) for x in a.tests.read_text(encoding="utf-8").splitlines() if x.strip()]
    apart = {t["id"] for t in tests} | {t["doi"].lower() for t in tests if t["doi"]}
    articles = uj.read_articles(a.articles, apart)
    csv_text = a.csv.read_text(encoding="utf-8-sig")
    results, thresholds = [], []

    def run(name: str, rank, issn_of, area_of):
        r = measure(name, [rank(text_of(t)) for t in tests], tests, issn_of, area_of)
        results.append(r)
        print(f"{name:44} 1ª {r['top1']:5.1f}%  3 {r['top3']:5.1f}%  5 {r['top5']:5.1f}%  10 {r['top10']:5.1f}%  "
              f"mesma área em 1º {r['subject_top1']:5.1f}%", flush=True)
        return r

    full = uj.build(csv_text, a.csv_date, articles)
    issn_of = {j["id"]: j["issn"] for j in full["journals"]}
    area_of = {i: (j["areas"] or ["?"])[0] for j in full["journals"] for i in j["issn"]}
    with open(uj.CURATED, encoding="utf-8-sig", newline="") as f:
        curated = list(csv.DictReader(f))
    known = {i for c in curated for i in uj.issns(c["issn"])}
    inside = [t for t in tests if known & set(issn_of.get(t["journal_id"], []))]
    print(f"{len(tests)} resumos, {len(full['journals'])} revistas; {len(inside)} resumos de revistas das 118\n")

    run("before (118 revistas)", before(curated), issn_of, area_of)
    if inside:
        old = before(curated)
        r = measure("before, só resumos das 118", [old(text_of(t)) for t in inside], inside, issn_of, area_of)
        results.append(r)
        print(f"{r['name']:44} 1ª {r['top1']:5.1f}%  3 {r['top3']:5.1f}%  5 {r['top5']:5.1f}%  (n={r['n']})")

    word_scores: list[dict[int, float]] = []
    for name, data in (("record", uj.build(csv_text, a.csv_date)), ("articles", full)):
        index = suggest.Index(data)
        kept: list[dict[int, float]] = []

        def rank(text: str, index=index, kept=kept) -> list[list[str]]:
            sims, _, _ = index.similarities(text)
            kept.append(sims)
            order = sorted(sims, key=lambda j: (-sims[j], index.journals[j]["id"]))
            return [index.journals[j]["issn"] for j in order[:20]]

        run(name, rank, issn_of, area_of)
        word_scores = kept

    # what each cut on the similarity of the first journal keeps, to choose the thresholds
    for cut in (0.0, 0.05, 0.08, 0.10, 0.12, 0.15, 0.18, 0.20, 0.25, 0.30, 0.35, 0.40):
        hit = answered = 0
        for t, sims in zip(tests, word_scores, strict=True):
            order = sorted(sims, key=lambda j: -sims[j])[:5]
            if order and sims[order[0]] >= cut:
                answered += 1
                hit += any(full["journals"][j]["id"] == t["journal_id"] for j in order)
        thresholds.append({"cut": cut, "answered": answered, "top5_when_answered": round(100 * hit / max(answered, 1), 1)})
    print("\ncorte  responde  acerto entre as 5 quando responde")
    for t in thresholds:
        print(f"{t['cut']:.2f}   {t['answered']:4}/{len(tests)}  {t['top5_when_answered']:5.1f}%")

    names = list(MODELS) if a.models == ["all"] else a.models
    if names:
        import numpy as np

        rows = full["journals"]
        texts, owner = [], []
        for j, row in enumerate(rows):
            arts = [x for i in row["issn"] for x in articles.get(i, [])][:a.model_articles]
            for x in arts or [{"title": row["name"], "abstract": ""}]:
                texts.append(f"{x['title']}\n{x['abstract']}"[:2000])
                owner.append(j)
        print()
        for name in names:
            _, q_prefix, d_prefix, _ = MODELS[name]
            d = model_vectors(name, texts, d_prefix)
            centre = np.zeros((len(rows), d.shape[1]), dtype="float32")
            np.add.at(centre, np.array(owner), d)
            centre /= np.maximum(np.linalg.norm(centre, axis=1, keepdims=True), 1e-9)
            sims = model_vectors(name, [text_of(t) for t in tests], q_prefix) @ centre.T
            for mix in (0.0, 0.3, 0.5):
                ranked = []
                for i in range(len(tests)):
                    s = (sims[i] - sims[i].mean()) / (sims[i].std() or 1)
                    if mix:
                        w = np.zeros(len(rows), dtype="float32")
                        for j, x in word_scores[i].items():
                            w[j] = x
                        s = (1 - mix) * s + mix * (w - w.mean()) / (w.std() or 1)
                    ranked.append([rows[j]["issn"] for j in np.argsort(-s)[:20]])
                short = name.split("/")[-1] + (f"+w{mix}" if mix else "")
                r = measure(short, ranked, tests, issn_of, area_of)
                r["download_mb_int8"] = MODELS[name][3]
                results.append(r)
                print(f"{short:44} 1ª {r['top1']:5.1f}%  3 {r['top3']:5.1f}%  5 {r['top5']:5.1f}%  "
                      f"10 {r['top10']:5.1f}%  mesma área em 1º {r['subject_top1']:5.1f}%", flush=True)
    if a.json:
        a.json.write_text(json.dumps({"doaj_date": a.csv_date, "tests": len(tests), "journals": len(full["journals"]),
                                      "results": results, "thresholds": thresholds}, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
