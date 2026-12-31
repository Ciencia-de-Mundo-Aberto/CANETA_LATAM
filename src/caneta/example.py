"""The example article: invented (people, places, data and references), with mistakes put there on purpose, so that
anyone can see what the check does before opening an article of their own."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from . import config, manuscript_checks, manuscript_import, overview
from . import project as store
from .sections import guess_kind

FOLDER = Path(__file__).parent / "data" / "example"


def source(lang: str) -> Path:
    return FOLDER / f"{lang if lang in config.LANGS else 'pt_BR'}.md"


@lru_cache(maxsize=len(config.LANGS))
def points(lang: str) -> list[dict]:
    """What the check really finds in the example: the first page shows some of it."""
    _, parts = manuscript_import.split(source(lang).read_text(encoding="utf-8"))
    sections = [(f"s{n}", p.title, guess_kind(p.title), p.body) for n, p in enumerate(parts)]
    whole = manuscript_checks.Manuscript([manuscript_checks.Part(*s) for s in sections])
    return overview.of(whole, sections, [])


def open_project(lang: str) -> store.Project:
    """The example as a project; the one already there in this language, if any, with what was changed in it."""
    for proj in store.list_projects():
        if proj.data.get("example") == source(lang).stem:
            return proj
    proj = manuscript_import.import_article(source(lang), lang=source(lang).stem)
    proj.data["example"] = source(lang).stem
    proj.save()
    return proj
