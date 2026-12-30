"""Images of the exported document come from the project's own folder.

A manuscript can hold a link to a file that is somewhere else on the computer. The exported file would carry
that image without the author seeing it, or lose it on another computer. Only files of the project go in; in
the place of the others the document shows which image is missing."""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import quote, unquote

from .i18n import tr
from .project import Project

FOLDERS = ("", "material/latex-source")  # where a manuscript's links start from; export gives pandoc the same
ONLINE = re.compile(r"(https?://|data:image/)", re.I)
TEX_FILE = re.compile(r"\\(?:includegraphics|includepdf|includesvg|input|include|verbatiminput|lstinputlisting)\b\*?"
                      r"\s*(?:\[[^\]]*\]\s*)*\{([^{}]*)\}")


def _inside(project: Project, path: Path) -> bool:
    return path.resolve().is_relative_to(project.path.resolve())


def find(project: Project, link: str) -> Path | None:
    """The project's file a link points to, or None when it does not exist or is outside the project."""
    for folder in FOLDERS:
        try:
            path = (project.path / folder / unquote(link)).resolve()
            if path.is_file():
                return path if _inside(project, path) else None
        except (OSError, ValueError):  # not a name this system accepts
            continue
    return None


def _missing(alt: str, link: str) -> dict:
    text = "[" + tr("image_left_out", name=alt or Path(link.replace("\\", "/")).name) + "]"
    return {"t": "Strong", "c": [{"t": "Str", "c": text}]}


def _text(node) -> str:
    if isinstance(node, list):
        return "".join(map(_text, node))
    if not isinstance(node, dict):
        return ""
    kind, content = node.get("t"), node.get("c")
    return content if kind == "Str" else " " if kind in ("Space", "SoftBreak") else _text(content)


def _walk(project: Project, node):
    if isinstance(node, list):
        return [_walk(project, x) for x in node]
    if not isinstance(node, dict):
        return node
    if node.get("t") == "Image":
        attr, alt, (link, title) = node["c"]
        if ONLINE.match(link):
            return node
        path = find(project, link)
        if path is None:
            return _missing(_text(alt).strip(), unquote(link))
        relative = path.relative_to(project.path.resolve()).as_posix()
        return {"t": "Image", "c": [attr, _walk(project, alt), [quote(relative), title]]}
    if node.get("t") in ("RawInline", "RawBlock") and node["c"][0] in ("tex", "latex"):
        return {"t": node["t"], "c": [node["c"][0], TEX_FILE.sub(lambda m: _own_tex_file(project, m), node["c"][1])]}
    return {k: _walk(project, v) for k, v in node.items()}


def _own_tex_file(project: Project, m: re.Match) -> str:
    name = m.group(1).strip()
    if "\\" not in name and "~" not in name and any(_inside(project, project.path / f / name) for f in FOLDERS):
        return m.group(0)
    return r"\textbf{[" + tr("image_left_out", name=re.sub(r"[^\w.\- ]", " ", name.replace("\\", "/").split("/")[-1])) + "]}"


def own_only(project: Project, md: str) -> str:
    """The Markdown document as pandoc JSON, with nothing but the project's own files in it."""
    import pypandoc

    return json.dumps(_walk(project, json.loads(pypandoc.convert_text(md, "json", format="markdown"))))
