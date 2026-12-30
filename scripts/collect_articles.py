"""Collect recent articles of the free journals, to describe each journal by what it publishes.

    uv run python scripts/collect_articles.py --csv doaj.csv --csv-date 2026-12-30 --out articles.jsonl
    uv run python scripts/collect_articles.py ... --test-set 300 --test-out tests/data/abstracts.jsonl

Source: DOAJ article API (https://doaj.org/api/docs), article metadata under CC0. DOAJ allows two requests per
second; this script makes one request per journal and keeps the answers in --cache, so a weekly run only asks
again about the oldest ones (--refresh-days) and an interrupted run continues where it stopped.

--test-set sets apart real abstracts to measure the suggestions: at most two per journal, spread over subject,
country and language. Those articles never enter the profiles."""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_journals as uj  # noqa: E402

from caneta import suggest  # noqa: E402
from caneta.sections import fold  # noqa: E402

API = "https://doaj.org/api/search/articles/issn:{issn}?pageSize={n}&sort=created_date:desc"
PAUSE = 0.6  # seconds between requests: under DOAJ's limit of two per second
FUNCTION_WORDS = {
    "pt": set("o os um uma da do das dos no na nos nas pelo pela com sao foi foram nao mais ao aos entre sobre".split()),
    "es": set("el los un una del las en por con son fue fueron no mas al entre sobre y es la que se su".split()),
    "en": set("the of and in to is was were for with that this by on are as from an be which it".split()),
}


def guess_language(text: str) -> str:
    words = Counter(re.findall(r"[a-z]+", fold(text)))
    score = {lang: sum(words[w] for w in ws) for lang, ws in FUNCTION_WORDS.items()}
    return max(score, key=lambda k: score[k])


def record(res: dict, issn: str) -> dict:
    b = res.get("bibjson") or {}
    doi = next((i.get("id") for i in b.get("identifier") or [] if (i.get("type") or "").lower() == "doi"), "")
    link = next((x.get("url") for x in b.get("link") or [] if x.get("url")), "")
    return {"id": res.get("id"), "issn": issn, "doi": doi or "", "url": link or "", "year": b.get("year"),
            "title": b.get("title") or "", "keywords": b.get("keywords") or [], "abstract": b.get("abstract") or ""}


def fetch(issn: str, n: int) -> list[dict]:
    req = urllib.request.Request(API.format(issn=issn, n=n), headers={"User-Agent": uj.USER_AGENT})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - fixed https address
                return [record(x, issn) for x in json.load(r).get("results") or []]
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 4:
                raise
            wait = exc.headers.get("Retry-After", "")
            time.sleep(min(60, float(wait) if wait.isdigit() else 3 * 2 ** attempt))
        except OSError:
            if attempt == 4:
                raise
            time.sleep(3 * 2 ** attempt)
    return []


def collect(journals: list[dict], cache: Path, per_journal: int, refresh_days: int, limit: int | None) -> int:
    """Ask DOAJ about journals without a recent answer in the cache, oldest first; return how many failed."""
    cache.mkdir(parents=True, exist_ok=True)

    def age(j: dict) -> float:
        f = cache / f"{j['id']}.json"
        return (time.time() - f.stat().st_mtime) / 86400 if f.exists() else 1e9

    todo = sorted((j for j in journals if age(j) > refresh_days), key=lambda j: -age(j))[:limit]
    failed = 0
    for n, j in enumerate(todo, 1):
        try:
            got: list[dict] = []
            for issn in j["issn"]:  # articles are filed under the print or the online ISSN
                got = fetch(issn, per_journal)
                time.sleep(PAUSE)
                if got:
                    break
            (cache / f"{j['id']}.json").write_text(json.dumps(got, ensure_ascii=False), encoding="utf-8")
        except (OSError, ValueError) as exc:
            failed += 1
            print(f"{j['id']}: {exc}", file=sys.stderr)
        if n % 100 == 0:
            print(f"{n}/{len(todo)} revistas", flush=True)
    return failed


def pick_test_set(journals: list[dict], articles: dict[str, list[dict]], size: int, seed: int = 7) -> list[dict]:
    """Round-robin over (subject, country, language), so that no large group dominates."""
    rng = random.Random(seed)
    buckets: dict[tuple, list[dict]] = {}
    for j in journals:
        pool = [a for a in articles.get(j["id"], []) if 600 <= len(a["abstract"]) <= 4000 and a["title"]]
        if j["region"] == "other" or len(articles.get(j["id"], [])) < 15 or len(pool) < 2:
            continue  # too few articles left to describe the journal without the ones set apart
        for a in rng.sample(pool, 2):
            lang = guess_language(a["abstract"])
            area = (j["areas"] or ["?"])[0]
            buckets.setdefault((area, j["country"], lang), []).append(
                {**a, "journal_id": j["id"], "journal": j["name"], "country": j["country"], "area": area,
                 "language": lang, "license": "CC0 (metadados do DOAJ)"})
    keys = sorted(buckets)
    rng.shuffle(keys)
    for k in keys:
        rng.shuffle(buckets[k])
    out: list[dict] = []
    while len(out) < size and any(buckets.values()):
        for k in keys:
            if buckets[k] and len(out) < size:
                out.append(buckets[k].pop())
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--csv", type=Path, help="DOAJ journal CSV already downloaded (default: download it)")
    p.add_argument("--csv-date", default=date.today().isoformat())
    p.add_argument("--cache", type=Path, default=uj.ROOT / "build" / "doaj-articles")
    p.add_argument("--out", type=Path, default=uj.ROOT / "build" / "articles.jsonl")
    p.add_argument("--per-journal", type=int, default=60)
    p.add_argument("--refresh-days", type=int, default=56)
    p.add_argument("--limit", type=int, help="ask about at most this many journals in this run")
    p.add_argument("--test-set", type=int, default=0, help="how many abstracts to set apart")
    p.add_argument("--test-out", type=Path, default=uj.ROOT / "build" / "abstracts.jsonl")
    a = p.parse_args(argv)
    try:
        rows = uj.read_csv(a.csv.read_text(encoding="utf-8-sig") if a.csv else uj.download())
    except (uj.ListError, OSError, ValueError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    journals = [j for j in (uj.from_doaj(r, a.csv_date) for r in rows) if j and j["status"] == suggest.DOAJ]
    failed = collect(journals, a.cache, a.per_journal, a.refresh_days, a.limit)
    articles = {}
    for j in journals:
        f = a.cache / f"{j['id']}.json"
        articles[j["id"]] = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    apart: set[str] = set()
    if a.test_set:
        tests = pick_test_set(journals, articles, a.test_set)
        apart = {t["id"] for t in tests}
        a.test_out.parent.mkdir(parents=True, exist_ok=True)
        a.test_out.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in tests), encoding="utf-8")
        print(f"{len(tests)} resumos de teste em {a.test_out}")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        n = 0
        for arts in articles.values():
            for art in arts:
                if art["id"] not in apart:
                    f.write(json.dumps(art, ensure_ascii=False) + "\n")
                    n += 1
    have = sum(bool(x) for x in articles.values())
    print(f"{n} artigos de {have} das {len(journals)} revistas gratuitas em {a.out}; {failed} consultas falharam")
    return 1 if failed > len(journals) * 0.05 else 0


if __name__ == "__main__":
    sys.exit(main())
