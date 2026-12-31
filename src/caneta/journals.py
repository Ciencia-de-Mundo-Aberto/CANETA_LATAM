"""Journals: suggestions for a manuscript, live check of fees in DOAJ, and templates.

The suggestions come from suggest.py over the list built from DOAJ. The hand-made index (_INDICE_GERAL.csv, 118
journals) adds scope, Qualis and templates to the journals it covers. Templates are not redistributed: they are
downloaded on demand from the journal's own site (URL in data/journals/templates.json)."""

from __future__ import annotations

import csv
import json
import re
from functools import lru_cache
from pathlib import Path

from . import suggest
from .sections import fold

DATA = Path(__file__).parent / "data" / "journals"
INDEX = DATA / "_INDICE_GERAL.csv"
TEMPLATES = DATA / "templates.json"
STOPWORDS = set("""
a o os as um uma uns umas de da do das dos em no na nos nas por para com sem sob sobre entre e ou que se seu sua
seus suas como mais menos muito ja nao sim ser estar foi sao este esta estes estas isso esse essa ao aos pelo pela
el la los las un una unos unas del al y o en con por para sin sobre entre que se su sus como mas es son fue
the of and or in on at to for with by from as is are was were be been this that these those an a its it their
revista journal article artigo articulo research pesquisa investigacion study estudo estudio studies estudos
trabalho trabalhos trabajo trabajos work works paper papers resultados results resultado result metodo metodos
methods method objetivo objective aims scope escopo publica publicar publish publishes original originais
cientifico cientifica scientific cientificos area areas campo field also tambem tambien new novo nueva nuevo
mostram mostra aumenta descreve describe describes presente present apresenta neste nesta
revistas periodico periodicos journals articulos artigos articles
aberto aberta abiertos abierto abierta open acesso acceso access gratuito gratuita gratuitos gratis free
diamante diamond online conteudo contenido content licenca licencia license creative commons issn qualis
publicacao publicacoes publicacion publicaciones publication publications pares peer review avaliados
""".split())
STEM = 5  # compare the first 5 letters: biologia/biology/biología → "biolo", marinho/marine/marino → "marin"


def tokens(text: str) -> list[str]:
    """Folded, stopword-free word stems, so pt/es/en texts and scopes can match each other."""
    return [w[:STEM] for w in re.findall(r"[a-z]{3,}", fold(suggest.MARKUP.sub(" ", text))) if w not in STOPWORDS]


@lru_cache(maxsize=1)
def load_index() -> list[dict]:
    with open(INDEX, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["id"] = f"{r['area']}/{r['pasta']}"
    return rows


@lru_cache(maxsize=1)
def templates_map() -> dict:
    try:
        return json.loads(TEMPLATES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(journal_id: str) -> dict | None:
    """By ISSN, or by the "<area>/<folder>" id that projects made before version 0.1.12 stored."""
    return next((r for r in suggest.index().journals
                 if journal_id in r["issn"] or journal_id == r.get("curated")), None)


def suggest_for(text: str, k: int = 5, region: str = "la") -> dict:
    """The journals closest to the text: {"level": good|weak|none|short, "results": [...]} (see suggest.py).
    region: "la" (Latin America and the Caribbean), "ib" (plus Spain and Portugal) or "all"."""
    allowed = {"la": {"la"}, "ib": {"la", "ib"}}.get(region)
    return suggest.index().suggest(text, k, lambda r: not allowed or r["region"] in allowed)


def meta() -> dict:
    return suggest.index().meta


def day(iso: str, lang: str) -> str:
    """2026-12-30 → 30/12/2026, except in English, where the order would be ambiguous."""
    y, m, d = (iso.split("-") + ["", ""])[:3]
    return iso if lang == "en" or not d else f"{d}/{m}/{y}"


def find(query: str, k: int = 20) -> list[dict]:
    """Journals whose name has every word of the query, or whose ISSN it is."""
    words = re.findall(r"[a-z0-9]+", fold(query))
    if not words:
        return []
    issn = query.strip().upper()
    hits = [r for r in suggest.index().journals
            if issn in r["issn"] or all(w in fold(r["name"]) for w in words)]
    return sorted(hits, key=lambda r: (len(r["name"]), r["name"]))[:k]


def curated(row: dict) -> dict:
    """The line of the hand-made index (template, scope, Qualis) for a journal, or {}."""
    return next((r for r in load_index() if r["id"] == row.get("curated")), {})


def to_ask(rows: list[dict]) -> list[str]:
    """The journals DOAJ will really be asked about (the others were answered less than 30 days ago)."""
    from latam_oa_mcp import server as mcp

    known = mcp._load_diamond_cache()
    return [r["id"] for r in rows if any(i.strip().upper() not in known for i in r["issn"])]


def doaj_status(rows: list[dict]) -> dict[str, dict]:
    """Ask DOAJ now whether these journals are still free: {id: {"status", "checked"}}. Only their ISSNs are
    sent. Answers are kept for 30 days; `checked` is the day DOAJ really answered. Raises httpx.HTTPError."""
    import asyncio
    from datetime import datetime

    import httpx
    from latam_oa_mcp import server as mcp

    async def ask() -> dict:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15, connect=5), follow_redirects=True,
                                     headers={"User-Agent": mcp.USER_AGENT}) as client:
            return await mcp._diamond_lookup(client, [i for r in rows for i in r["issn"]])

    found = asyncio.run(ask())
    out = {}
    for r in rows:
        answers = [found[i] for i in r["issn"] if i in found]
        hit = next((a for a in answers if a["journal"]), None)
        if hit:
            apc, other = hit["journal"].get("has_apc"), hit["journal"].get("has_other_charges")
            status = suggest.CHARGES if apc or other else \
                suggest.DOAJ if apc is False and other is False else suggest.UNCONFIRMED
        else:  # not in DOAJ: what is left is the journal's own word, when we have it
            status = suggest.JOURNAL if r["status"] == suggest.JOURNAL else suggest.UNCONFIRMED
        day = (hit or answers[0])["checked"] if answers else None
        if status == suggest.JOURNAL or day is None:
            out[r["id"]] = {"status": status, "checked": r["checked"]}
        else:
            out[r["id"]] = {"status": status, "checked": datetime.fromtimestamp(day).date().isoformat()}
    return out


def profile(row: dict) -> dict:
    """What the project stores when a journal is chosen."""
    own = curated(row)
    return {"id": row["id"], "name": row["name"], "issn": " / ".join(row["issn"]), "country": row["country"],
            "languages": row["languages"], "qualis": row.get("qualis"), "status": row["status"],
            "checked": row["checked"], "evidence": row["evidence"], "url": row["url"],
            "guidelines": row["guidelines"], "escopo": (own.get("escopo") or "; ".join(row["keywords"]))[:800],
            "template_types": own.get("template_types")}


def template_sources(journal_id: str) -> list[dict]:
    row = get(journal_id) or {}
    return templates_map().get(row.get("curated") or journal_id, [])


def _template_ok(name: str, status: int, content: bytes) -> bool:
    is_html = content.lstrip()[:15].lower().startswith((b"<!doctype", b"<html"))
    is_office_or_zip = content[:4] in (b"PK\x03\x04", b"\xd0\xcf\x11\xe0")
    is_tex = name.lower().endswith((".tex", ".cls", ".sty", ".bst"))
    return status == 200 and not is_html and (is_office_or_zip or is_tex)


def fetch_template(journal_id: str, dest_dir: Path, attempts: int = 3) -> list[Path]:
    """Download the journal's own template files (from its site) into dest_dir. Journal servers (OJS) often
    refuse one of several quick downloads, so each file is retried a few times with a pause."""
    import time

    import httpx

    dest_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    with httpx.Client(follow_redirects=True, timeout=60,
                      headers={"User-Agent": "Mozilla/5.0 (compatible; CANETA/0.1)"}) as client:
        for item in template_sources(journal_id):
            url, name = item.get("url"), Path(item.get("file", "template")).name
            if not url or not url.startswith(("http://", "https://")):
                continue
            target = dest_dir / name
            if target.exists():
                saved.append(target)
                continue
            for attempt in range(attempts):
                if attempt:
                    time.sleep(1.5 * attempt)
                try:
                    r = client.get(url)
                except httpx.HTTPError:
                    continue
                if _template_ok(name, r.status_code, r.content):
                    target.write_bytes(r.content)
                    saved.append(target)
                    break
                if r.status_code == 404:  # gone for good: no point retrying
                    break
    return saved
