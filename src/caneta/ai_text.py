"""Which sentences of the manuscript the AI wrote (assisted mode).

Accepting a proposal records the sentences it brought, as they were accepted. The page highlights the ones
still there word for word; when the author rewrites one, its mark goes away. The record itself stays in the
project log, so the declaration of AI use can count every accepted proposal.

    ai_text.json   {section id: [{"at", "purpose", "provider", "model", "sentences": [...]}]}"""

from __future__ import annotations

import re

from .evidence import raw_sentences
from .project import Project, now, read_json, write_json

FILE = "ai_text.json"


def _load(project: Project) -> dict:
    data = read_json(project.path / FILE, {})
    return data if isinstance(data, dict) else {}


def new_sentences(accepted: str, *authored: str) -> list[str]:
    """Sentences of the accepted text that were in none of the author's versions."""
    own = {" ".join(s.split()) for text in authored for s in raw_sentences(text)}
    return [s for s in raw_sentences(accepted) if " ".join(s.split()) not in own]


def record(project: Project, section_id: str, purpose: str, provider: str, model: str, accepted: str,
           *authored: str) -> int:
    sentences = new_sentences(accepted, *authored)
    if sentences:
        with project.lock:
            data = _load(project)
            data.setdefault(section_id, []).append({"at": now(), "purpose": purpose, "provider": provider,
                                                    "model": model, "sentences": sentences})
            write_json(project.path / FILE, data)
    project.log("ai_text_accepted", section=section_id, purpose=purpose, provider=provider, model=model,
                sentences=len(sentences), words=sum(len(re.findall(r"[^\W_]+", s)) for s in sentences))
    return len(sentences)


def still_there(project: Project, section_id: str, text: str) -> list[str]:
    """Sentences written by the AI that are in the section exactly as they were accepted."""
    found = [s for entry in _load(project).get(section_id, []) for s in entry.get("sentences", []) if s in text]
    return list(dict.fromkeys(found))
