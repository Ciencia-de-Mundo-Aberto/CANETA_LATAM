"""The sheet to print: what is still open in the article, what was not checked, and what the program can say about AI
and about what left the computer. It is for the author to show an advisor or a co-author before submitting; it never
says the article is ready.

What left the computer comes from the project log. An event is written before anything is sent, so a request that
failed counts too: "sent" (journals, grammar, ORCID), "ai_call", "mcp_search", "mcp_fulltext", "references_completed"."""

from __future__ import annotations

from . import overview, prepare
from .i18n import tr
from .project import Project

LANGUAGETOOL = "languagetool.org"


def _titles(project: Project, ids) -> str:
    known = [s.title for s in project.sections if s.id in set(ids)]
    return ", ".join(known) or tr("sheet_gone")


def ai(project: Project) -> list[str]:
    """One or two sentences on AI. The program only knows about itself, and says so."""
    calls = [e for e in project.events(None) if e.get("event") == "ai_call"]
    if not calls:
        return [tr("sheet_ai_none"), tr("sheet_ai_outside")]
    used = prepare.usage(project)
    models = list(dict.fromkeys(f"{e.get('model') or '?'} ({who(e)})" for e in calls))
    text = tr("sheet_ai_text", where=_titles(project, used["accepted"])) if used["accepted"] else tr("sheet_ai_no_text")
    return [tr("sheet_ai_used", n=len(calls), models=", ".join(models)), text, tr("sheet_ai_outside")]


def who(call: dict) -> str:
    provider = str(call.get("provider") or "?")
    if stayed(call):
        return tr("sheet_here")
    return prepare.PROVIDER_NAMES.get(provider) or call.get("host") or provider


def stayed(call: dict) -> bool:
    """Whether an AI call was answered by this computer (Ollama, unless its address is another machine)."""
    return call.get("provider") == "ollama" and not call.get("host")


def left(project: Project) -> list[str]:
    """What the program sent somewhere, one line for each destination; [] when the log has nothing."""
    events = project.events(None)
    sent = [e for e in events if e.get("event") == "sent"]
    out = []
    away = [e for e in events if e.get("event") == "ai_call" and not stayed(e)]
    for name in dict.fromkeys(map(who, away)):
        out.append(tr("sheet_left_ai", who=name, where=_titles(project, {e.get("section") for e in away if who(e) == name})))
    for host in dict.fromkeys(e["to"] for e in sent if e.get("what") == "text"):
        out.append(tr("sheet_left_grammar", who="LanguageTool" if host == LANGUAGETOOL else f"LanguageTool ({host})",
                      where=_titles(project, {e.get("section") for e in sent if e["to"] == host})))
    if searches := sum(e.get("event") == "mcp_search" for e in events):
        out.append(tr("sheet_left_search", n=searches))
    if any(e.get("event") == "mcp_fulltext" or e.get("event") == "references_completed" and
           (e.get("missing") or any(e.get(k) for k in ("abstract", "page", "fulltext"))) for e in events):
        out.append(tr("sheet_left_references"))
    if any(e.get("what") == "orcid" for e in sent):
        out.append(tr("sheet_left_orcid"))
    if asked := {j for e in sent if e.get("what") == "issn" for j in e.get("journals") or []}:
        out.append(tr("sheet_left_doaj", n=len(asked)))
    return out


def of(project: Project) -> dict:
    found, aside = overview.points(project)
    for p in found:
        p["brief"] = overview.shown(p["excerpt"], 70)
    items = prepare.checklist(project)
    return {"found": found, "urgent": [p for p in found if p["urgent"]], "aside": aside,
            "subjects": overview.by_subject([p for p in found if not p["urgent"]]),
            "todo": [i for i in items if i["state"] == "todo"],
            "check": [i for i in items if i["state"] == "check" and i["id"] != "findings"],
            "ai": ai(project), "left": left(project), "since": not project.data.get("departures")}
