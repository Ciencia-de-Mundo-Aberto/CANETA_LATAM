"""The whole article on one page: what the rules find in every section, the most serious first (no AI).

The points are worked out again every time the page opens, so what the author corrected leaves by itself. The only
thing stored is what the author set aside ("does not apply"), in project.data["set_aside"] (see rounds.mark)."""

from __future__ import annotations

import re

from . import grounding, manuscript_checks
from .project import Project
from .review import rounds
from .review.schemas import RANK

# the rules of grounding.py and manuscript_checks.py, by subject, in the order the page shows them
SUBJECTS = {"numbers": ("4", "14", "15", "20"), "citations": ("1", "11", "12", "13"), "claims": ("3", "21"),
            "text": ("5", "6", "7", "10", "17", "18", "19"), "floats": ("16",)}
SUBJECT_OF = {rule: name for name, rules in SUBJECTS.items() for rule in rules}
URGENT = RANK["alta"]


def of(whole: manuscript_checks.Manuscript, sections: list[tuple[str, str, str, str]], refs: list[dict],
       material: str = "", word_limits: dict[str, int] | None = None) -> list[dict]:
    """The points of a manuscript; sections are (id, title, kind, text)."""
    return in_order(once(_all(whole, sections, refs, material, word_limits)))


def _all(whole, sections, refs, material, word_limits) -> list[dict]:
    out = []
    for sid, title, kind, text in sections:
        if not text.strip():
            continue
        found = rounds.by_rules(whole, sid, text, kind, refs, material, (word_limits or {}).get(kind))
        found = [f for f in found if f["rule"] != "11" or f["prioridade"] != "baixa"]  # normal in Word: "Prepare" says it once
        for g in rounds.make_groups(found, 0):
            out.append(g | {"section": sid, "section_title": title, "shown": shown(g["excerpt"]), "mark": rounds.mark(sid, g),
                            "subject": SUBJECT_OF.get(g["members"][0]["rule"], "text"),
                            "urgent": RANK[g["prioridade"]] >= URGENT,
                            "says": list(dict.fromkeys(m["descricao"] for m in g["members"]))})
    return out


ONE_THING = {"12", "19"}  # rules whose message names the thing itself: a citation, the versions of the program


def once(points: list[dict]) -> list[dict]:
    """The same problem in several places is one point, with the other places in "also"."""
    seen: dict[tuple, dict] = {}
    out = []
    for p in points:
        key = tuple(p["says"])
        if {m["rule"] for m in p["members"]} <= ONE_THING and key in seen:
            first = seen[key]
            first["also"].append(p)
            first["mark"] += "," + p["mark"]
        else:
            seen[key] = p = p | {"also": []}
            out.append(p)
    return out


def shown(excerpt: str, size: int = 150) -> str:
    """The passage as the reader sees it: no formatting marks, and not cut in the middle of a word."""
    plain = " ".join(re.sub(r"[*_`\\]+", "", excerpt).split())
    return plain if len(plain) <= size else plain[:size].rsplit(" ", 1)[0] + "…"


def in_order(points: list[dict]) -> list[dict]:
    """The most serious first; among equals, one of each subject before the second of any, so that the first lines
    show the variety of what was found."""
    turn: dict[tuple, int] = {}
    keys = []
    for p in points:
        rank = -RANK[p["prioridade"]]
        n = turn[rank, p["subject"]] = turn.get((rank, p["subject"]), 0) + 1
        keys.append((rank, n, list(SUBJECTS).index(p["subject"])))
    return [p for _, p in sorted(zip(keys, points, strict=True), key=lambda x: x[0])]


def points(project: Project) -> tuple[list[dict], list[dict]]:
    """(points still standing, points the author set aside)."""
    sections = [(s.id, s.title, s.kind, project.read_section(s.id)) for s in project.sections]
    limit = rounds._word_limit(project, "abstract")
    found = _all(manuscript_checks.Manuscript.of(project), sections, project.references(), rounds.material_text(project),
               {"abstract": limit} if limit else None)
    refused = {m for sid, *_ in sections for m in rounds.refused(project, sid)}
    standing, aside = [p for p in found if p["mark"] not in refused], [p for p in found if p["mark"] in refused]
    return in_order(once(standing)), in_order(once(aside))


def first(found: list[dict], n: int = 5) -> list[dict]:
    """Where to start: the most serious ones, or the first of the list when none is serious."""
    return [p for p in found if p["urgent"]][:n] or found[:3]


def by_subject(found: list[dict]) -> list[tuple[str, list[dict]]]:
    return [(name, mine) for name in SUBJECTS if (mine := [p for p in found if p["subject"] == name])]


def set_aside(project: Project, mark: str) -> None:
    project.data["set_aside"] = [*dict.fromkeys([*(project.data.get("set_aside") or []), *mark.split(",")])]
    project.save()


def bring_back(project: Project) -> None:
    """Undo every "does not apply" said on the overview (what was rejected in a review, with a reason, stays)."""
    project.data["set_aside"] = []
    project.save()


def words(project: Project) -> int:
    """Without the list of references."""
    return sum(grounding.count_words(p.text) for p in manuscript_checks.Manuscript.of(project).prose)
