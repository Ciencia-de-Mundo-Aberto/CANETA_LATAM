"""Passages that prove something: find a quote in a text and give back the text's own words.

A model can say that a source supports a sentence and quote words the source never had. Nothing quoted by a
model is shown to the author before locate() finds it in the source; what is shown is the source's passage,
never the model's copy of it. The same goes for the author's sentences: they are matched to the section."""

from __future__ import annotations

import re
import unicodedata

from . import discovery
from .grounding import SENTENCE
from .project import Project

MIN_CHARS, MIN_WORDS = 20, 4
IGNORED = set("*_`#|\u00ad") | set("\"'“”‘’«»") | set("-‐‑‒–—―−")  # Markdown marks, quotes and hyphens vary in PDFs


def _comparable(text: str) -> tuple[str, list[int]]:
    """Lower-case letters and digits with single spaces, and the position of each one in `text`."""
    chars, where, hyphen = [], [], False
    for i, c in enumerate(text):
        if c in IGNORED:
            hyphen = c in "-‐‑\u00ad"
            continue
        if c.isspace():
            if not (hyphen and c in "\r\n") and chars and chars[-1] != " ":
                chars.append(" ")
                where.append(i)
            hyphen = hyphen and c in "\r\n"  # a word broken at the end of a line goes on in the next one
            continue
        hyphen = False
        for x in unicodedata.normalize("NFKC", c).lower():
            chars.append(x)
            where.append(i)
    return "".join(chars), where


def locate(quote: str, text: str, min_chars: int = MIN_CHARS, min_words: int = MIN_WORDS) -> str | None:
    """The passage of `text` that `quote` copies (whole words; case, spacing and hyphenation do not count),
    or None. Too short a quote proves nothing."""
    text = unicodedata.normalize("NFC", text or "")
    wanted = _comparable(unicodedata.normalize("NFC", str(quote or "")))[0].strip(" .,;:…[]")
    if len(wanted) < min_chars or len(wanted.split()) < min_words:
        return None
    body, where = _comparable(text)
    at = body.find(wanted)
    while at >= 0:
        end = at + len(wanted)
        if not (at and body[at - 1].isalnum()) and not (end < len(body) and body[end].isalnum()):
            return text[where[at]: where[end - 1] + 1]
        at = body.find(wanted, at + 1)
    return None


# ------------------------------------------------------------------ the author's sentences
def raw_sentences(text: str) -> list[str]:
    """Sentences exactly as written (line breaks kept), without headings, tables, images, formulas and code."""
    out = []
    for para in re.split(r"\n[ \t]*\n", re.sub(r"```.*?```", "\n\n", text, flags=re.S)):
        if para.strip() and not para.lstrip().startswith(("#", "|", "![", ":", "$$", "\\begin")):
            cuts = [0] + [m.end() for m in SENTENCE.finditer(para)] + [len(para)]
            out += [s for a, b in zip(cuts, cuts[1:], strict=False) if (s := para[a:b].strip())]
    return out


def sentence_of(quote: str, text: str) -> str | None:
    """The whole sentence of the section that a quote comes from, when it appears exactly once."""
    found = locate(quote, text, min_chars=8, min_words=2)
    if not found:
        return None
    whole = next((s for s in raw_sentences(unicodedata.normalize("NFC", text)) if found in s), found)
    return whole if text.count(whole) == 1 else None


# ------------------------------------------------------------------ the sources
def source_texts(project: Project, ref: dict) -> list[tuple[str, str]]:
    """Everything the project holds of a source: [(kind, text)], kind = abstract | fulltext | page."""
    page = (ref.get("caneta") or {}).get("page_text")
    found = [("abstract", ref.get("abstract")), ("fulltext", discovery.read_fulltext(project, ref)), ("page", page)]
    return [(kind, str(text)) for kind, text in found if str(text or "").strip()]


def in_source(project: Project, ref: dict, quote: str) -> dict | None:
    """{"kind", "text"}: the passage of the source that the quote copies, or None when the source has no such words."""
    for kind, text in source_texts(project, ref):
        found = locate(quote, text)
        if found:
            return {"kind": kind, "text": " ".join(found.split())}
    return None


def basis(project: Project, ref: dict, section_text: str, chars: int = 1500) -> str:
    """What the model gets to read of a source: the abstract and, when downloaded, the paragraphs of the full
    text closest to the section. '' when only the title is known."""
    from .writing import fulltext_excerpts

    names = {"abstract": "Resumo", "fulltext": "Trechos do texto completo", "page": "Conteúdo da página"}
    out = []
    for kind, text in source_texts(project, ref):
        if kind == "fulltext":
            text = fulltext_excerpts(project, [ref["id"]], section_text, per_work=chars).get(ref["id"]) or text
        out.append(f"{names[kind]}: {' '.join(text.split())[:chars]}")
    return "\n  ".join(out)
