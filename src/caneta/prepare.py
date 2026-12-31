"""Ready to submit? What is missing (counted or found by the program, no AI) and the declaration of AI use.

checklist() returns items {"id", "state", "title", "detail", "url"}, where state is
    todo    something is missing or over a limit
    check   only the author can tell; the item says what was found
    info    a count, when the guidelines give no limit
    ok      fine as it is"""

from __future__ import annotations

import re

from . import ai_text, authors, grounding, images, references
from .i18n import tr, translator
from .manuscript_checks import REFERENCE_LIST
from .norms import KEYWORD, LIMITS, STATEMENTS
from .project import Project
from .review import rounds
from .sections import fold

LANG_TITLES = {"pt": r"resumo", "es": r"resumen", "en": r"abstract|summary"}
COMMON = {"pt": "o os as um uma de do da dos das em no na nos nas que com para por foi foram ao mais nao sao entre",
          "es": "el la los las un una de del en que con para por fue fueron al mas no son entre y se lo sus",
          "en": "the of and in to a with for was were that by on is are this from we an as between"}
KEYWORDS_LINE = re.compile(rf"^[\W_]*{KEYWORD}[\W_]*?[:.—–-][*_\s]*(.+)$", re.I | re.M)
ORDER = {"todo": 0, "check": 1, "info": 2, "ok": 3}
STATEMENT_TITLES = {**STATEMENTS, "ethics": rf"{STATEMENTS['ethics']}|\b(?:etica|ethics)\b"}
AGENCY = r"\b(?:cnpq|capes|fapesp|fape\w{1,3}|faperj|finep|conicet|anid|conacyt|conahcyt|minciencias)\b"
# an article may write about CAPES; the statement says who paid for this work
OWN_FUNDING = re.compile(rf"\b(?:apoi|financi|fund|support|bols|beca|grant|agradec|acknowledg)\w*[^.]{{0,120}}{AGENCY}[^.]*\b"
                         rf"(?:process|proc|grant|edital|codigo|code|bolsista|trabalho|autor|work|study|trabajo)|"
                         rf"\b(?:est[ea]|presente|this|our|nosso|nossa|o|a|os|as|the) (?:trabalho|pesquisa|estudo|autor\w*|work|study|"
                         rf"research|authors?|trabajo|estudio)\b[^.]{{0,60}}\b(?:apoi|financi|fund|support|bols|beca|recebe)\w*[^.]{{0,120}}(?:{AGENCY}|"
                         rf"\b(?:bolsas?|becas?|grants?|funding|financiam\w+|financiaci\w+)\b)|\b(?:agradec|acknowledg)\w*[^.]{{0,80}}{AGENCY}|"
                         r"\b(?:financiamento|financiacion|financiamiento|funding)\s*:")
SUPPORT = r"|\b(?:cnpq|capes|fapesp|fape\w{1,3}|faperj|finep|conicet|anid|conacyt|conahcyt|minciencias|bolsas?|becas?|grants?)\b"


# ------------------------------------------------------------------ the journal's guidelines
def get_norms(project: Project) -> dict:
    data = project.data.get("norms") or {}
    limits = {k: v for k, v in (data.get("limits") or {}).items() if k in LIMITS and isinstance(v, int) and v > 0}
    return {"text": str(data.get("text") or ""), "limits": limits, "languages": list(data.get("languages") or []),
            "blind": bool(data.get("blind")), "statements": list(data.get("statements") or []),
            "found": dict(data.get("found") or {})}


# ------------------------------------------------------------------ abstracts and keywords
def guess_language(text: str) -> str:
    words = re.findall(r"[a-z]+", fold(text))
    return max(COMMON, key=lambda lang: sum(w in COMMON[lang].split() for w in words))


def split_keywords(line: str) -> list[str]:
    parts = line.split(";") if ";" in line else line.split(",") if "," in line else re.split(r"\.\s+", line)
    return [p for p in (x.strip(" .*_") for x in parts) if p]


def abstracts(project: Project) -> list[dict]:
    """Each abstract of the manuscript: {"lang", "section", "words", "chars", "keywords"}. One section may hold
    several, each under its own heading ("## Abstract")."""
    out = []
    for s in project.sections:
        if s.kind != "abstract":
            continue
        title, body = s.title, []
        blocks = []
        for line in project.read_section(s.id).splitlines():
            bare = fold(re.sub(r"[#*_:.\s]+", " ", line)).strip()
            if re.fullmatch("|".join(LANG_TITLES.values()), bare):
                blocks.append((title, "\n".join(body)))
                title, body = bare, []
            else:
                body.append(line)
        blocks.append((title, "\n".join(body)))
        for head, text in blocks:
            if not text.strip():
                continue
            own = grounding.without_keywords(text)
            named = next((lang for lang, t in LANG_TITLES.items() if re.search(rf"\b(?:{t})\b", fold(head))), None)
            guessed = guess_language(own) if grounding.count_words(own) >= 15 else None
            lang = guessed or named or project.lang[:2]
            m = KEYWORDS_LINE.search(text)
            out.append({"lang": lang, "titled": named or lang, "head": head.strip().capitalize(), "section": s.id, "words": grounding.count_words(own),
                        "chars": len(" ".join(grounding.plain(own).split())),
                        "keywords": split_keywords(m.group(1)) if m else []})
    for s in project.sections:  # keywords in a section of their own
        if s.kind != "abstract" and re.fullmatch(rf"\W*{KEYWORD}\W*", fold(s.title)) and project.read_section(s.id).strip():
            words = split_keywords(" ".join(project.read_section(s.id).split()))
            lang = "en" if "word" in fold(s.title) else "es" if re.search(r"palabras|descriptores", fold(s.title)) else "pt"
            for a in out:
                if a["lang"] == lang and not a["keywords"]:
                    a["keywords"] = words
    return out


# ------------------------------------------------------------------ the checklist
def checklist(project: Project) -> list[dict]:
    norms, base = get_norms(project), f"/p/{project.slug}"
    limits = norms["limits"]
    texts = {s.id: project.read_section(s.id) for s in project.sections}
    refs = project.references()
    whole = "\n\n".join(texts.values())
    items: list[dict] = []

    def add(name: str, state: str, detail: str = "", url: str = "", **kw) -> None:
        items.append({"id": name, "state": state, "title": tr(f"prep_{name}"), "detail": detail and tr(detail, **kw),
                      "url": base + url if url else ""})

    def against(name: str, n: int, low: int | None, high: int | None, url: str, unit: str, **kw) -> None:
        kw |= {"n": n, "low": low, "high": high, "unit": tr(unit)}
        if high and n > high:
            add(name, "todo", "prep_over", url, extra=n - high, **kw)
        elif low and n < low:
            add(name, "todo", "prep_under", url, **kw)
        else:
            add(name, "ok" if low or high else "info", "prep_within" if low or high else "prep_no_limit", url, **kw)

    # the journal, the title, the abstracts
    if not project.journal:
        add("journal", "todo", "prep_journal_none", "/journal")
    if not norms["text"] and not limits:
        add("norms", "check", "prep_norms_none", "/prepare#normas")
    if limits.get("title_words"):
        against("title", grounding.count_words(project.title), None, limits["title_words"], "", "unit_words")
    found = abstracts(project)
    first = next((s.id for s in project.sections if s.kind == "abstract"), None)
    if not found:
        add("abstract", "todo", "prep_abstract_none", f"/s/{first}" if first else "")
    for a in found:
        where = {"lang": tr(f"lang_{a['lang']}")}
        by_chars = limits.get("abstract_chars") and not limits.get("abstract_words")
        against("abstract", a["chars"] if by_chars else a["words"], limits.get("abstract_min_words"),
                limits.get("abstract_chars") if by_chars else limits.get("abstract_words"), f"/s/{a['section']}",
                "unit_chars" if by_chars else "unit_words")
        items[-1]["title"] += f" ({where['lang']})"
        if a["keywords"]:
            against("keywords", len(a["keywords"]), limits.get("keywords_min"), limits.get("keywords_max"),
                    f"/s/{a['section']}", "unit_keywords")
        else:
            add("keywords", "todo", "prep_keywords_none", f"/s/{a['section']}")
        items[-1]["title"] += f" ({where['lang']})"
    for a in found:
        if a["titled"] != a["lang"] and a["titled"] not in {x["lang"] for x in found}:
            add("abstract_lang", "todo", "prep_abstract_lang_other", f"/s/{a['section']}", head=a["head"],
                lang=tr(f"lang_{a['lang']}"), titled=tr(f"lang_{a['titled']}"))
    missing = [lang for lang in norms["languages"] if lang not in {a["lang"] for a in found}]
    if missing and found:
        add("languages", "todo", "prep_languages_missing", f"/s/{first}",
            langs=", ".join(tr(f"lang_{x}") for x in missing))

    # the text
    empty = [s for s in project.sections if not texts[s.id].strip() and s.id != first]
    if empty:
        add("empty", "todo", "prep_list", f"/s/{empty[0].id}", what=", ".join(s.title for s in empty))
    body = [texts[s.id] for s in project.sections if s.kind != "abstract"]
    counted = [texts[s.id] for s in project.sections if not REFERENCE_LIST.fullmatch(fold(s.title).strip())]
    if limits.get("total_chars") and not limits.get("total_words"):
        against("total", len(" ".join(grounding.plain("\n".join(counted)).split())), None, limits["total_chars"],
                "", "unit_chars")
    else:
        against("total", sum(grounding.count_words(t) for t in counted), None, limits.get("total_words"), "",
                "unit_words")
    pending = [(s, m.group(0)) for s in project.sections for m in grounding.PLACEHOLDER.finditer(texts[s.id])]
    if pending:
        add("pending", "todo", "prep_pending_n", f"/s/{pending[0][0].id}", n=len(pending),
            what=", ".join(dict.fromkeys(s.title for s, _ in pending)))
    still_open = [(s, n) for s in project.sections if (n := rounds.open_groups(project, s.id))]
    if still_open:
        add("findings", "check", "prep_findings_n", f"/s/{still_open[0][0].id}#revisao",
            n=sum(n for _, n in still_open), what=", ".join(s.title for s, _ in still_open))
    links = [m.group(1) for m in re.finditer(r"!\[[^\]]*\]\(([^)\s]+)", whole)]
    lost = [i for i in dict.fromkeys(links) if not images.ONLINE.match(i) and images.find(project, i) is None]
    if lost:
        add("figures", "todo", "prep_list", "", what=", ".join(lost))

    # references
    cited, known = references.cited_keys(whole), {r["id"]: r for r in refs}
    unknown = [k for k in cited if k not in known]
    if unknown:
        add("unknown", "todo", "prep_list", "/references", what=", ".join("@" + k for k in unknown))
    unused = [k for k in known if k not in cited]
    if cited and unused:
        add("uncited", "check", "prep_uncited_n", "/references", n=len(unused),
            what=", ".join("@" + k for k in unused[:8]) + ("…" if len(unused) > 8 else ""))
    loose = grounding.loose_citations("\n\n".join(body))
    if loose and any(REFERENCE_LIST.fullmatch(fold(s.title).strip()) and texts[s.id].strip() for s in project.sections):
        add("loose", "check", "prep_loose_typed", "/references", n=len(loose))
    elif loose:
        where = next(s.id for s in project.sections if loose[0] in texts[s.id])
        add("loose", "todo", "prep_loose_n", f"/s/{where}", n=len(loose), what="; ".join(loose[:5]))
    partial = [k for k in cited if k in known and not (known[k].get("author") or known[k].get("editor"))
               or k in known and not all(known[k].get(f) for f in ("issued", "title"))]
    if partial:
        add("partial", "todo", "prep_partial_list", "/references", what=", ".join("@" + k for k in partial))
    if not cited and not loose:
        add("references", "check", "prep_references_none", "/references")
    elif not unknown and not loose and not partial:
        add("references", "ok", "prep_references_ok", "/references", n=len(cited))

    # who signs, and whether the journal should know
    people = authors.get(project)
    if not people:
        add("authors", "todo", "prep_authors_none", "/authors")
    elif not any(a["corresponding"] and a["email"] for a in people):
        add("authors", "todo", "prep_authors_contact", "/authors")
    else:
        add("authors", "ok", "prep_authors_ok", "/authors", n=len(people))
    if "orcid" in norms["statements"] and (without := [a["name"] for a in people if not a["orcid"]]):
        add("orcid", "todo", "prep_list", "/authors", what=", ".join(without))
    if authors.blind(project):
        leaks = authors.leaks(project)
        thanks = [s.title for s in project.sections if re.search(r"agradec|acknowledg", fold(s.title))]
        if leaks:
            add("anonymous", "todo", "prep_leaks", "/authors", what="; ".join(f"{t}: {n}" for t, n in leaks[:5]))
        else:
            add("anonymous", "check", "prep_anonymous_thanks" if thanks else "prep_anonymous_ok", "/authors",
                what=", ".join(thanks))
    elif norms["blind"]:
        add("anonymous", "todo", "prep_anonymous_off", "/authors")

    # statements
    for name in ("funding", "conflict", "data", "ethics", "contributions"):
        required = name in norms["statements"]
        if not required and name not in ("funding", "conflict"):
            continue
        words = STATEMENT_TITLES[name] + (SUPPORT if name == "funding" else "")
        said = OWN_FUNDING if name == "funding" else re.compile(STATEMENTS[name])
        # a section with that name says it; only then a mention somewhere in the text
        where = next((s for s in project.sections if re.search(words, fold(s.title)) and texts[s.id].strip()), None) or \
            next((s for s in project.sections if any(said.search(fold(x)) for x in grounding.sentences(texts[s.id]))), None)
        if where:
            add(name, "check", "prep_statement_found", f"/s/{where.id}", what=where.title)
        else:
            add(name, "todo" if required else "check", "prep_statement_required" if required else "prep_statement_ask")
    used = usage(project)
    placed = declared_section(project)
    in_abstract = any(re.search(STATEMENTS["ai_use"], fold(texts[s.id])) for s in project.sections if s.kind == "abstract")
    if placed:
        add("ai", "ok" if in_abstract or not used["calls"] else "check",
            "prep_ai_ok" if in_abstract or not used["calls"] else "prep_ai_abstract", "/prepare#declaracao")
    elif used["calls"]:
        add("ai", "todo", "prep_ai_missing", "/prepare#declaracao", n=used["calls"])
    else:
        add("ai", "check", "prep_ai_unused", "/prepare#declaracao")
    return sorted(items, key=lambda i: ORDER[i["state"]])


# ------------------------------------------------------------------ the declaration of AI use
PROVIDER_NAMES = {"claude-cli": "Anthropic", "anthropic-api": "Anthropic", "codex-cli": "OpenAI", "codex-free": "OpenAI",
                  "openai-api": "OpenAI", "nvidia-nim": "NVIDIA NIM"}
PURPOSES = ("review", "suggest_sources", "compare_table", "polish", "enrich_intro", "compare_results", "interactive_edit")
AI_ACCEPTED = re.compile(r"^ia (\w+) aceita$")
DECLARATION_TITLE = {"pt_BR": "Declaração de uso de IA", "es": "Declaración de uso de IA", "en": "Statement on the use of AI"}
IS_DECLARATION = re.compile(r"\b(?:declaracao|declaracion|statement|declaration)\b.*\b(?:ia|ai|inteligencia artificial|"
                            r"artificial intelligence)\b|\b(?:uso|use)\b.*\b(?:ia|ai|inteligencia artificial|"
                            r"artificial intelligence)\b")


def usage(project: Project) -> dict:
    """What the project log says about AI: calls that got an answer, by model and purpose, and accepted text."""
    calls = [e for e in project.events(None) if e.get("event") == "ai_call" and e.get("ok")]
    models: dict[tuple[str, str], int] = {}
    purposes: dict[str, set] = {}
    for e in calls:
        model = (str(e.get("model") or ""), str(e.get("provider") or ""))
        models[model] = models.get(model, 0) + 1
        purposes.setdefault(str(e.get("purpose")), set()).add(e.get("section"))
    accepted, sentences = set(), 0
    for e in project.events(None):
        if e.get("event") == "ai_text_accepted" and e.get("sentences"):
            accepted.add(e.get("section"))
            sentences += int(e["sentences"])
        elif e.get("event") == "section_written" and AI_ACCEPTED.match(str(e.get("reason"))):
            accepted.add(e.get("section"))  # projects from before the sentences were counted
    kept = {s.id: len(ai_text.still_there(project, s.id, project.read_section(s.id))) for s in project.sections}
    return {"calls": len(calls), "models": models, "purposes": purposes, "accepted": accepted, "sentences": sentences,
            "kept": sum(kept.values()), "from": calls[0]["at"][:10] if calls else "", "to": calls[-1]["at"][:10] if calls else ""}


def _listed(values: list[str], t) -> str:
    return values[0] if len(values) == 1 else ", ".join(values[:-1]) + f" {t('and')} {values[-1]}"


def declaration(project: Project) -> str:
    """A draft written from the log, in the language of the manuscript. No AI is used to write it."""
    t, used = translator(project.lang), usage(project)
    if not used["calls"]:
        return t("decl_none")
    names = {s.id: s.title for s in project.sections}

    def titles(ids) -> str:
        known = [names[s.id] for s in project.sections if s.id in ids]
        return _listed(known, t) if known else t("decl_removed_sections")

    def day(iso: str) -> str:
        y, m, d = iso.split("-")
        return iso if project.lang == "en" else f"{d}/{m}/{y}"

    models = [f"{m or '?'} ({PROVIDER_NAMES.get(p) or (t('decl_local') if p == 'ollama' else p)})" for m, p in used["models"]]
    when = t("decl_on", day=day(used["from"])) if used["from"] == used["to"] else \
        t("decl_between", start=day(used["from"]), end=day(used["to"]))
    lines = [t("decl_tools", models=_listed(models, t), when=when)]
    purposes = [p for p in PURPOSES if p in used["purposes"]]
    lines += ["", t("decl_purposes")] + [f"- {t('decl_' + p)} ({titles(used['purposes'][p])})" for p in purposes]
    if used["accepted"]:
        lines += ["", t("decl_accepted", where=titles(used["accepted"]))]
    else:
        lines += ["", t("decl_no_text")]
    return "\n".join(lines)


def declared_section(project: Project):
    """The section of the manuscript that holds the declaration, if there is one."""
    return next((s for s in project.sections
                 if IS_DECLARATION.search(fold(s.title)) and project.read_section(s.id).strip()), None)


def put_in_manuscript(project: Project, text: str):
    """Write the declaration in its section, creating it at the end when there is none."""
    section = next((s for s in project.sections if IS_DECLARATION.search(fold(s.title))), None)
    if section is None:
        title = DECLARATION_TITLE.get(project.lang, DECLARATION_TITLE["pt_BR"])
        return project.add_section(title, "custom", text.strip() + "\n")
    project.write_section(section.id, text.strip() + "\n", "declaracao de ia")
    return section
