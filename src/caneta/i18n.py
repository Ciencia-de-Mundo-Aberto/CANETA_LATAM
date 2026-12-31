"""UI strings in pt-BR, es and en (flat keys; missing keys fall back to pt-BR, then to the key)."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from . import config

FOLDER = Path(__file__).parent / "locales"


@cache
def strings(lang: str) -> dict:
    try:
        return json.loads((FOLDER / f"{lang}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def translator(lang: str):
    own, base = strings(lang), strings("pt_BR")

    def t(key: str, /, **kw) -> str:
        text = own.get(key) or base.get(key) or key
        return text.format(**kw) if kw else text

    return t


def tr(key: str, /, **kw) -> str:
    """A string in the author's interface language, for messages written outside the templates."""
    return translator(config.load().lang)(key, **kw)


def preferred(accept_language: str) -> str:
    """The interface language for a browser's Accept-Language header; Portuguese when it asks for none of ours."""
    for item in accept_language.lower().split(","):
        code = item.split(";")[0].strip()[:2]
        if code in ("pt", "es", "en"):
            return {"pt": "pt_BR"}.get(code, code)
    return "pt_BR"
