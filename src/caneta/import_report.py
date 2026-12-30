"""What an imported article loses, told to the author instead of vanishing.

pandoc brings text, headings, tables, formulas, notes and images. It leaves out comments, settles tracked changes
(insertions stay, deletions go) and turns the citations of Zotero, Mendeley and EndNote into plain text, cut from
their references. This only counts them, in the original file."""

from __future__ import annotations

import html
import re
import zipfile
from pathlib import Path

MAX_PART = 80 * 1024 * 1024
KINDS = ("citations", "comments", "changes", "charts", "bibs")


def _part(archive: zipfile.ZipFile, name: str) -> str:
    try:
        info = archive.getinfo(name)
        return archive.read(info).decode("utf-8", "replace") if info.file_size <= MAX_PART else ""
    except (KeyError, zipfile.BadZipFile, OSError, RuntimeError):
        return ""


def _docx(archive: zipfile.ZipFile) -> dict[str, int]:
    body = _part(archive, "word/document.xml") + _part(archive, "word/footnotes.xml")
    # a field's instruction may be split into several runs
    fields = html.unescape("".join(re.findall(r"<w:instrText[^>]*>([^<]*)</w:instrText>", body)))
    return {
        "citations": len(re.findall(r"ADDIN\s+(?:ZOTERO_ITEM|CSL_CITATION|EN\.CITE(?!\.DATA))", fields))
        + len(re.findall(r'<w:tag w:val="MENDELEY_CITATION', body)),
        "comments": len(re.findall(r"<w:comment\b", _part(archive, "word/comments.xml"))),
        "changes": len(re.findall(r"<w:(?:ins|del|moveFrom|moveTo)\b", body)),
        "charts": len(re.findall(r"<c:chart\b", body)),
    }


def _odt(archive: zipfile.ZipFile) -> dict[str, int]:
    body = _part(archive, "content.xml")
    return {
        "citations": len(re.findall(r'<text:reference-mark-start [^>]*text:name="(?:ZOTERO_ITEM|CSL_CITATION)', body)),
        "comments": len(re.findall(r"<office:annotation\b(?!-end)", body)),
        "changes": len(re.findall(r"<text:changed-region\b", body)),
        "charts": 0,
    }


def lost(path: Path) -> dict[str, int]:
    """{kind: how many}, only what the file has; {} for formats without these things or a file that cannot be read."""
    reader = {".docx": _docx, ".odt": _odt}.get(path.suffix.lower())
    if not reader:
        return {}
    try:
        with zipfile.ZipFile(path) as archive:
            return {kind: n for kind, n in reader(archive).items() if n}
    except (zipfile.BadZipFile, OSError):
        return {}
