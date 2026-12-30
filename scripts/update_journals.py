"""Build src/caneta/data/journals/list.json, the list of free journals behind the suggestions.

    uv run python scripts/update_journals.py                          # download the DOAJ journal CSV and rebuild
    uv run python scripts/update_journals.py --csv doaj.csv --csv-date 2026-12-30 --articles articles.jsonl

Source: DOAJ journal CSV (https://doaj.org/csv), journal metadata under CC0. DOAJ refreshes the public file within
30 days. A journal enters the list when DOAJ says it charges no publication fee ("APC" = No) AND no other fee
("Has other fees" = No), and either its publisher is in Latin America and the Caribbean, Spain or Portugal, or it
accepts manuscripts in Portuguese or Spanish. The journals curated by hand (_INDICE_GERAL.csv: templates, scope, Qualis) are merged by ISSN; one that DOAJ does not list
stays, marked with what its own site says.

--articles takes the file written by scripts/collect_articles.py (one JSON per line: issn, title, keywords,
abstract). With it, each journal is described by what it publishes, which matches far better than keywords.

The script stops, writing nothing, when the CSV is not what it expects: missing columns, or a list much smaller
than the one already there."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

from caneta import suggest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src" / "caneta" / "data" / "journals"
CURATED = DATA / "_INDICE_GERAL.csv"
CURATED_DATE = "2026-10-25"  # when the fee pages of the curated journals were read
CSV_URL = "https://doaj.org/csv"
USER_AGENT = "CANETA (+https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM)"

COUNTRIES = {  # name in the DOAJ CSV (and in the curated index) → ISO code
    "Argentina": "AR", "Bolivia": "BO", "Bolivia, Plurinational State of": "BO", "Brazil": "BR", "Chile": "CL",
    "Colombia": "CO", "Costa Rica": "CR", "Cuba": "CU", "Dominican Republic": "DO", "Ecuador": "EC",
    "El Salvador": "SV", "Guatemala": "GT", "Haiti": "HT", "Honduras": "HN", "Jamaica": "JM", "Mexico": "MX",
    "Nicaragua": "NI", "Panama": "PA", "Paraguay": "PY", "Peru": "PE", "Puerto Rico": "PR",
    "Trinidad and Tobago": "TT", "Uruguay": "UY", "Venezuela": "VE", "Venezuela, Bolivarian Republic of": "VE",
    "Barbados": "BB", "Guyana": "GY", "Suriname": "SR", "Belize": "BZ", "Bahamas": "BS",
    "Spain": "ES", "Portugal": "PT",
    # outside the region: journals that accept Portuguese or Spanish, or that are in the curated index
    "Slovenia": "SI", "Serbia": "RS", "Croatia": "HR", "France": "FR",
    "International (Centre Mersenne, France)": "FR", "Australia": "AU", "USA": "US", "United States": "US",
    "Germany": "DE", "Canada": "CA", "United Kingdom": "GB", "Netherlands": "NL", "Italy": "IT", "Poland": "PL",
    "Romania": "RO", "Switzerland": "CH", "Austria": "AT", "Belgium": "BE", "Sweden": "SE", "Norway": "NO",
    "Denmark": "DK", "Finland": "FI", "Hungary": "HU", "Czechia": "CZ", "Czech Republic": "CZ", "Slovakia": "SK",
    "Bulgaria": "BG", "Greece": "GR", "Ukraine": "UA", "Russian Federation": "RU", "Lithuania": "LT",
    "Latvia": "LV", "Estonia": "EE", "Mozambique": "MZ", "Angola": "AO", "Cape Verde": "CV", "Cabo Verde": "CV",
    "Morocco": "MA", "Algeria": "DZ", "Egypt": "EG", "South Africa": "ZA", "Indonesia": "ID", "India": "IN",
    "Japan": "JP", "Israel": "IL", "Ireland": "IE", "Andorra": "AD", "Luxembourg": "LU", "Türkiye": "TR",
    "Turkey": "TR", "Moldova, Republic of": "MD", "Bosnia and Herzegovina": "BA", "North Macedonia": "MK",
    "Kenya": "KE", "Malta": "MT", "Taiwan, Province of China": "TW", "Tunisia": "TN",
}
LATIN_AMERICA = set("AR BO BR CL CO CR CU DO EC SV GT HT HN JM MX NI PA PY PE PR TT UY VE BB GY SR BZ BS".split())
IBERIA = {"ES", "PT"}
LANGUAGES = {"Portuguese": "pt", "Spanish": "es", "Spanish; Castilian": "es", "English": "en", "French": "fr",
             "Italian": "it", "German": "de", "Galician": "gl", "Catalan": "ca", "Catalan; Valencian": "ca",
             "Basque": "eu", "Guarani": "gn", "Quechua": "qu", "Polish": "pl", "Russian": "ru", "Romanian": "ro",
             "Arabic": "ar", "Slovenian": "sl", "Dutch": "nl", "Ukrainian": "uk", "Croatian": "hr", "Chinese": "zh",
             "Serbian": "sr", "Czech": "cs", "Modern Greek (1453-)": "el", "Latin": "la", "Aragonese": "an",
             "Slovak": "sk", "Lithuanian": "lt", "Korean": "ko", "Japanese": "ja", "Hungarian": "hu",
             "Occitan (post 1500)": "oc", "Norwegian": "no", "Indonesian": "id", "Zulu": "zu", "Bulgarian": "bg",
             "Belarusian": "be", "Gujarati": "gu", "Haitian": "ht", "Yoruba": "yo", "Swahili (macrolanguage)": "sw",
             "Turkish": "tr", "Persian": "fa", "Hebrew": "he", "Swedish": "sv", "Danish": "da", "Finnish": "fi"}
NEEDED = ["Journal title", "Journal URL", "URL in DOAJ", "Journal ISSN (print version)",
          "Journal EISSN (online version)", "Keywords", "Languages in which the journal accepts manuscripts",
          "Publisher", "Country of publisher", "Review process", "URL for journal's instructions for authors",
          "Average number of weeks between article submission and publication", "APC", "APC information URL",
          "Has other fees", "Subjects"]
KEEP_TERMS = 80          # terms kept in each profile
ARTICLE_SHARE = 0.7      # weight of the published articles; the DOAJ record gets the rest
THRESHOLDS = {"weak": 0.10, "good": 0.20}  # see docs/indicacao-de-revistas.md
MIN_TERMS = 8            # shorter texts say too little


class ListError(Exception):
    pass


def region(country: str) -> str:
    return "la" if country in LATIN_AMERICA else "ib" if country in IBERIA else "other"


def yes_no(value: str) -> bool | None:
    return {"yes": True, "no": False}.get((value or "").strip().lower())


def issns(*values: str) -> list[str]:
    out = []
    for v in values:
        for i in (v or "").replace(" ", "").upper().split("/"):
            if len(i) == 9 and i[4] == "-" and i not in out:
                out.append(i)
    return out


def https(url: str) -> str:
    url = (url or "").strip()
    return url if url.startswith(("https://", "http://")) else ""


def areas(codes: str) -> list[str]:
    """Letters of the Library of Congress classes, which the page shows in the reader's language."""
    out = []
    for c in (codes or "").replace("|", ",").split(","):
        c = c.strip()[:1].upper()
        if c.isalpha() and c not in out:
            out.append(c)
    return out


def read_csv(text: str) -> list[dict]:
    rows = list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))
    missing = [c for c in NEEDED if not rows or c not in rows[0]]
    if missing:
        raise ListError(f"o CSV do DOAJ mudou; faltam as colunas: {', '.join(missing)}")
    return rows


def from_doaj(row: dict, checked: str, always: frozenset | set = frozenset()) -> dict | None:
    """One journal, or None when it is out of scope, has ended or has no valid ISSN. A journal whose ISSN is in
    `always` (the curated ones) is in scope wherever it is and whatever its languages."""
    name = row["Country of publisher"].strip()
    country = COUNTRIES.get(name, name)  # a country missing from the table keeps its English name
    langs = [LANGUAGES.get(x.strip(), x.strip())
             for x in row["Languages in which the journal accepts manuscripts"].split(",") if x.strip()]
    ids = issns(row["Journal EISSN (online version)"], row["Journal ISSN (print version)"])
    if not ids or (row.get("Continued By") or "").strip():
        return None
    if region(country) == "other" and not {"pt", "es"} & set(langs) and not always & set(ids):
        return None
    apc, other = yes_no(row["APC"]), yes_no(row["Has other fees"])
    status = suggest.DOAJ if apc is False and other is False else \
        suggest.CHARGES if apc or other else suggest.UNCONFIRMED
    weeks = row["Average number of weeks between article submission and publication"].strip()
    return {
        "id": ids[0], "issn": ids, "name": row["Journal title"].strip(), "publisher": row["Publisher"].strip(),
        "country": country, "region": region(country), "languages": langs,
        "areas": areas(row.get("LCC Codes", "")),
        "keywords": [k.strip() for k in row["Keywords"].split(",") if k.strip()][:6],
        "review": row["Review process"].strip(), "weeks": int(weeks) if weeks.isdigit() else None,
        "status": status, "checked": checked, "reviewed": (row.get("Last Full Review Date") or "")[:10],
        "url": https(row["Journal URL"]), "guidelines": https(row["URL for journal's instructions for authors"]),
        "evidence": https(row["URL in DOAJ"]) or f"https://doaj.org/toc/{ids[0]}",
        "_text": " ".join([row["Journal title"], row.get("Alternative title", ""), row["Keywords"],
                           row["Keywords"], row["Subjects"]]),
    }


def curated_rows() -> list[dict]:
    with open(CURATED, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def merge_curated(journals: list[dict], curated: list[dict]) -> list[dict]:
    by_issn = {i: j for j in journals for i in j["issn"]}
    out = list(journals)
    for c in curated:
        ids = issns(c["issn"])
        topics = " ".join([c["journal"], c["temas_principais"], c["subarea"]])
        extra = {"curated": f"{c['area']}/{c['pasta']}", "qualis": c["qualis_estrato"],
                 "qualis_years": c["qualis_quadrienio"], "qualis_area": c["qualis_area_mae"]}
        found = next((by_issn[i] for i in ids if i in by_issn), None)
        if found:
            found.update(extra)
            found["_text"] += " " + topics  # the scope repeats "open access, free, peer review" too much
            continue
        name = {"BR": "Brazil", "CO": "Colombia", "ES": "Spain"}.get(c["country"], c["country"])
        country = COUNTRIES[name]
        evidence = c["diamond_evidence_url"]
        # DOAJ was the evidence, and DOAJ no longer lists it: nothing backs the "free" claim now
        gone = "doaj.org" in evidence
        out.append({
            "id": ids[0], "issn": ids, "name": c["journal"], "publisher": c["publisher"], "country": country,
            "region": region(country), "languages": [], "areas": [],
            "keywords": [k.strip() for k in c["temas_principais"].split(";") if k.strip()][:6], "review": "", "weeks": None,
            "status": suggest.UNCONFIRMED if gone else suggest.JOURNAL, "checked": CURATED_DATE, "reviewed": "",
            "url": "", "guidelines": "", "evidence": f"https://doaj.org/toc/{ids[0]}" if gone else evidence,
            **extra, "_text": f"{topics} {c['escopo']}"})
    return out


def read_articles(path: Path, exclude: set[str]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            a = json.loads(line)
            if (a.get("doi") or "").lower() in exclude or a.get("id") in exclude:
                continue
            out.setdefault(a["issn"].upper(), []).append(a)
    return out


def article_text(a: dict) -> str:
    keywords = a.get("keywords") or []
    keywords = " ".join(keywords) if isinstance(keywords, list) else keywords
    return " ".join([a.get("title") or "", a.get("title") or "", keywords, keywords, a.get("abstract") or ""])


def build_profiles(journals: list[dict], articles: dict[str, list[dict]], keep: int = KEEP_TERMS,
                   share: float = ARTICLE_SHARE) -> tuple[list[str], list[int]]:
    """Fill row["profile"] = [term index, weight 1-255, …] and return the vocabulary and its IDF × 100."""
    lang = suggest.language()

    def count(text: str) -> Counter:
        return Counter(t for t, _ in lang.terms(text))

    records = [count(j["_text"]) for j in journals]
    published = [[count(article_text(a)) for i in j["issn"] for a in articles.get(i, [])] for j in journals]
    docs = [c for arts in published for c in arts] + records
    df = Counter(t for d in docs for t in d)
    # a term seen in a single document is usually a proper name or a typing error
    idf = {t: math.log((1 + len(docs)) / (1 + n)) + 1 for t, n in df.items() if n > 1 or not any(published)}
    profiles = []
    for rec, arts in zip(records, published, strict=True):
        mix: Counter = Counter()
        if arts:
            centre: Counter = Counter()
            for c in arts:
                for t, w in suggest.weigh(c, idf).items():
                    centre[t] += w
            norm = math.sqrt(sum(w * w for w in centre.values())) or 1.0
            for t, w in centre.items():
                mix[t] += share * w / norm
        for t, w in suggest.weigh(rec, idf).items():
            mix[t] += w * ((1 - share) if arts else 1.0)
        profiles.append(sorted(mix.items(), key=lambda x: (-x[1], x[0]))[:keep])
    vocab = sorted({t for p in profiles for t, _ in p})
    at = {t: i for i, t in enumerate(vocab)}
    for j, p in zip(journals, profiles, strict=True):
        top = p[0][1] if p else 1.0
        pairs = sorted((at[t], max(1, round(255 * w / top))) for t, w in p)
        j["profile"] = [x for pair in pairs for x in pair]
        del j["_text"]
    return vocab, [round(100 * idf[t]) for t in vocab]


def build(csv_text: str | None, checked: str, articles: dict[str, list[dict]] | None = None,
          sample: bool = False, **kw) -> dict:
    journals, charging = [], []
    curated = curated_rows()
    known = {i for c in curated for i in issns(c["issn"])}
    seen: set[str] = set()
    for row in read_csv(csv_text) if csv_text else []:
        j = from_doaj(row, checked, known)
        if not j or seen & set(j["issn"]) or (j["status"] == suggest.UNCONFIRMED and not known & set(j["issn"])):
            continue  # DOAJ does not say whether it charges: not enough to call it free
        seen |= set(j["issn"])
        (charging if j["status"] == suggest.CHARGES else journals).append(j)
    # a curated journal that started to charge stays in the file, so that the app can say so; it is never suggested
    journals += [j for j in charging if known & set(j["issn"])]
    journals = merge_curated(journals, curated)
    journals.sort(key=lambda j: j["id"])
    articles = articles or {}
    vocab, idf = build_profiles(journals, articles, **kw)
    free = [j for j in journals if j["status"] in (suggest.DOAJ, suggest.JOURNAL)]
    return {
        "meta": {
            "source": "DOAJ, https://doaj.org/csv" if csv_text else "índice próprio da CANETA",
            "license": "CC0 1.0 (metadados do DOAJ)", "doaj_date": checked if csv_text else "",
            "built": date.today().isoformat(), "sample": sample, "journals": len(free),
            "confirmed": sum(j["status"] == suggest.DOAJ for j in journals),
            "countries": len({j["country"] for j in free}), "articles": sum(len(a) for a in articles.values()),
            "min_terms": MIN_TERMS, "thresholds": THRESHOLDS},
        "terms": vocab, "idf": idf, "journals": journals}


def download() -> str:
    req = urllib.request.Request(CSV_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=300) as r:  # noqa: S310 - fixed https address
        return r.read().decode("utf-8-sig")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--csv", type=Path, help="DOAJ journal CSV already downloaded")
    p.add_argument("--csv-date", help="day the CSV was downloaded (YYYY-MM-DD); needed with --csv")
    p.add_argument("--articles", type=Path, help="articles.jsonl from scripts/collect_articles.py")
    p.add_argument("--exclude", type=Path, help="test set (.jsonl) whose articles must not enter the profiles")
    p.add_argument("--curated-only", action="store_true", help="no DOAJ: only the journals curated by hand")
    p.add_argument("--sample", action="store_true", help="mark the list as example data")
    p.add_argument("--allow-smaller", action="store_true", help="accept a list much smaller than the current one")
    p.add_argument("--out", type=Path, default=suggest.LIST)
    a = p.parse_args(argv)
    try:
        if a.curated_only:
            text, day = None, CURATED_DATE
        elif a.csv:
            if not a.csv_date:
                raise ListError("diga o dia em que o CSV foi baixado: --csv-date AAAA-MM-DD")
            text, day = a.csv.read_text(encoding="utf-8-sig"), date.fromisoformat(a.csv_date).isoformat()
        else:
            text, day = download(), date.today().isoformat()
        exclude: set[str] = set()
        if a.exclude:
            for line in a.exclude.read_text(encoding="utf-8").splitlines():
                t = json.loads(line)
                exclude |= {(t.get("doi") or "").lower(), t.get("id")} - {"", None}
        data = build(text, day, read_articles(a.articles, exclude) if a.articles else None, sample=a.sample)
        if a.out.exists() and not a.allow_smaller:
            before = json.loads(a.out.read_text(encoding="utf-8"))["meta"]["journals"]
            if data["meta"]["journals"] < 0.8 * before:
                raise ListError(f"a lista nova tem {data['meta']['journals']} revistas, e a atual tem {before}; "
                                "confira o CSV ou use --allow-smaller")
    except (ListError, OSError, ValueError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    a.out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    m = data["meta"]
    print(f"{m['journals']} revistas gratuitas de {m['countries']} países ({m['confirmed']} conferidas no DOAJ em "
          f"{m['doaj_date'] or '-'}), {m['articles']} artigos nos perfis, {a.out.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
