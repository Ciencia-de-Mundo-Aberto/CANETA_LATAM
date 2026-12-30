"""Build the journal suggestion page (static, three languages) into build/site/.

    uv run python scripts/build_site.py [--list list.json] [--out build/site]
    python -m http.server -d build/site          # then open http://localhost:8000

Everything the page needs is copied next to it: no server, no key, no account and nothing from other sites.
Publishing on GitHub Pages is done by .github/workflows/page.yml, which only runs when someone starts it."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup

from caneta import suggest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
REPO = "https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM"
PAGES = {"pt": "index.html", "es": "es/index.html", "en": "en/index.html"}
NAMES = {"pt": "Português", "es": "Español", "en": "English"}
USED_BY_SCRIPT = ["loading", "load_error", "submit", "found_good", "found_weak", "found_none", "found_short", "good_note",
                  "weak_note", "none_note", "short_note", "why", "free_doaj", "free_journal", "free_unconfirmed", "languages", "weeks",
                  "weeks_value", "review", "reviews", "topics", "qualis", "qualis_value", "site", "guidelines",
                  "evidence_doaj", "evidence_journal", "example_text"]


def day(iso: str, lang: str) -> str:
    return iso if lang == "en" else "/".join(reversed(iso.split("-")))


def number(n: int, lang: str) -> str:
    return f"{n:,}" if lang == "en" else f"{n:,}".replace(",", ".")


def build(out: Path, list_file: Path = suggest.LIST) -> None:
    texts = json.loads((WEB / "texts.json").read_text(encoding="utf-8"))
    meta = json.loads(list_file.read_text(encoding="utf-8"))["meta"]
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    sources = [WEB / "app.js", WEB / "suggest.js", WEB / "style.css", suggest.LANGUAGE,
               ROOT / "src" / "caneta" / "web" / "static" / "caneta.svg"]
    for f in sources:
        shutil.copy2(f, out / f.name)
    shutil.copy2(list_file, out / "list.json")
    version = hashlib.sha256(b"".join((out / n).read_bytes() for n in sorted(p.name for p in out.iterdir()))).hexdigest()[:10]
    env = Environment(loader=FileSystemLoader(WEB), autoescape=True, undefined=StrictUndefined, trim_blocks=True)
    for lang, path in PAGES.items():
        t = texts[lang]
        values = {"n": number(meta["journals"], lang), "countries": meta["countries"]}
        note = t["list_doaj"].format(day=day(meta["doaj_date"], lang), **values) if meta["doaj_date"] else \
            t["list_own"].format(**values)
        data = json.dumps({k: t[k] for k in USED_BY_SCRIPT}, ensure_ascii=False).replace("<", "\\u003c")
        html = env.get_template("page.html").render(
            t=t, lang=lang, pages=PAGES, names=NAMES, root="" if lang == "pt" else "../", version=version, repo=REPO,
            meta=meta, count=values["n"], list_note=note, list_bytes=(out / "list.json").stat().st_size,
            texts_json=Markup(data))  # noqa: S704 - our own texts, with "<" escaped above
        (out / path).parent.mkdir(exist_ok=True)
        (out / path).write_text(html, encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--list", type=Path, default=suggest.LIST)
    p.add_argument("--out", type=Path, default=ROOT / "build" / "site")
    a = p.parse_args()
    build(a.out, a.list)
    size = sum(f.stat().st_size for f in a.out.rglob("*") if f.is_file())
    print(f"página pronta em {a.out} ({size / 1e6:.1f} MB)")
