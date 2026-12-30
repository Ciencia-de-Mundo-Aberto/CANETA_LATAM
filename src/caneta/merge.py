"""Three-way merge of a section, sentence by sentence: what the author typed while the AI worked is kept."""

from __future__ import annotations

import difflib
import re

PIECE = re.compile(r"(\s*\n\s*|(?<=[.!?…:;])\s+)")  # sentences and lines, with the spacing between them as pieces


def _pieces(text: str) -> list[str]:
    return [p for p in PIECE.split(text) if p]


def _changes(base: list[str], other: list[str]) -> list[tuple[int, int, str]]:
    """[(start, end, new text)]: what `other` puts in the place of base[start:end]."""
    ops = difflib.SequenceMatcher(None, base, other, autojunk=False).get_opcodes()
    return [(i1, i2, "".join(other[j1:j2])) for op, i1, i2, j1, j2 in ops if op != "equal"]


def _clash(a: tuple, b: tuple) -> bool:
    if a[0] == a[1] or b[0] == b[1]:  # an insertion clashes inside a changed stretch, or with another at its place
        return a[:2] == b[:2] or a[0] < b[0] < a[1] or b[0] < a[0] < b[1]
    return a[0] < b[1] and b[0] < a[1]


def merge(base: str, mine: str, theirs: str) -> tuple[str, list[str]]:
    """(text, left_out). `mine` always wins; changes of `theirs` that touch the same sentences are left out."""
    if mine == base:
        return theirs, []
    if theirs in (base, mine):
        return mine, []
    pieces = _pieces(base)
    kept = _changes(pieces, _pieces(mine))
    left_out = []
    for change in _changes(pieces, _pieces(theirs)):
        clashes = [m for m in kept if _clash(change, m)]
        if not clashes:
            kept.append(change)
        elif change not in clashes and change[2].strip():
            left_out.append(change[2].strip())
    out, at = [], 0
    for start, end, new in sorted(kept, key=lambda c: c[:2]):
        out += pieces[at:start] + [new]
        at = end
    return "".join(out + pieces[at:]), left_out
