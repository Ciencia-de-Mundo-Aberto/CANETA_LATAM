"""A Word file made from a PDF: every page brings its header as text, paragraphs are cut where lines or pages end, and
the page margin comes as a quotation. This puts the text back together; what the converter lost (links, tables cut in
pieces, a heading inside a table) stays lost, and the import report says so."""

from __future__ import annotations

import re

REPEATED = 5  # the same short paragraph this many times is the header or the footer of the pages
SHORT = 90
CUTS = 3  # paragraphs that stop in the middle of a sentence and go on after the header
KEPT = re.compile(r"[*_\s]*(?:fontes?|fuentes?|source|notas?|notes?|legenda|leyenda|legend)\b", re.I)  # under each table, not a header
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)(?:\{[^}]*\})?")
ENDS = re.compile(r"[.!?:;…][\"'”’)\]*_]*$")
BULLET = re.compile(r"^[•▪●◦]\s*")
JOINING = {"a", "o", "as", "os", "e", "ou", "de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas", "que", "com", "por",
           "para", "um", "uma", "ao", "à", "el", "la", "los", "las", "y", "en", "del", "con", "un", "una", "the", "of", "and",
           "to", "in", "for", "with", "an"}


def _key(block: str) -> str:
    return re.sub(r"[\d*_>\\\s]+", " ", block).strip().lower()


def _special(block: str) -> bool:
    """Not running text: a table, an image, a heading, a list, code."""
    return bool(re.match(r"\s*(?:\+[-=+]|\||-{3,}|#|!\[|[-*+] |\d+[.)] |```|\$\$|:)", block)) or "\n" in block and "  ---" in block


def _bold(block: str) -> bool:
    return bool(re.fullmatch(r"(?:\*{2,3}[^*]+\*{2,3}\s*)+", block))


def _goes_on(before: str, after: str) -> bool:
    """Whether `after` is the rest of the paragraph `before`."""
    if _special(before) and not before.startswith("- ") or _special(after) or ENDS.search(before):
        return False
    first = after.lstrip("*_“\"'(")[:1]
    if _bold(before) or _bold(after):
        return _bold(before) and _bold(after) and first.islower()
    last = re.sub(r"\W+$", "", before).rsplit(None, 1)[-1].lower() if before.split() else ""
    return first.islower() or before.endswith((",", "-", "–", "/")) or last in JOINING or len(before) > 60 and first.isdigit()


def tidy(md: str) -> tuple[str, bool]:
    """(text, whether it came from a PDF). A text that shows none of the signs comes back as it was."""
    blocks = [b.strip("\n") for b in re.split(r"\n>?[^\S\n]*(?=\n)", md) if b.strip(" \n>")]
    prose = [b for b in blocks if len(b) > SHORT and not _special(b.lstrip("> "))]
    quoted = len(prose) >= 10 and sum(b.startswith(">") for b in prose) * 2 > len(prose)
    if quoted:
        blocks = ["\n".join(re.sub(r"^> ?", "", line) for line in b.split("\n")) if b.startswith(">") else b for b in blocks]
        blocks = [part for b in blocks for part in re.split(r"\n[^\S\n]*\n", b) if part.strip()]
    times: dict[str, int] = {}
    for b in blocks:
        if len(b) <= SHORT and not KEPT.match(b) or IMAGE.fullmatch(b.strip()):
            times[_key(b)] = times.get(_key(b), 0) + 1
    headers = {k for k, n in times.items() if n >= REPEATED and len(re.sub(r"\W", "", k)) > 3}
    running = [b for b in blocks if _key(b) and _key(b) not in headers and not _special(b)]
    cuts = sum(len(a) > 60 and not ENDS.search(a) and b[:1].islower() for a, b in zip(running, running[1:], strict=False))
    if not quoted and (not headers or cuts < CUTS):  # a questionnaire also repeats short lines
        return md, False
    out: list[str] = []
    for b in blocks:
        if _key(b) in headers and (len(b) <= SHORT or IMAGE.fullmatch(b.strip())):
            continue
        if BULLET.match(b):
            b = "- " + BULLET.sub("", b)
        if out and out[-1] == "- ":
            out[-1] += b
        elif out and re.fullmatch(r"\**\d+(?:\.\d+)*\.?\**", out[-1]) and _bold(b):  # "1" and "INTRODUÇÃO" apart
            out[-1] += " " + b
        elif out and _goes_on(out[-1], b):
            out[-1] += ("" if re.search(r"\w-$", out[-1]) else " ") + b
        else:
            out.append(b)
    return "\n\n".join(out), True
