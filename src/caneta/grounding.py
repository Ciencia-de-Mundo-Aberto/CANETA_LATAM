"""Grounding rules: citations and claims must rest on what CANETA found (MCP) or the author provided.

Ten rules, softer than lccv-paper-maker's (no minimum citations, no forced diagrams, no word minimums,
no hard gates). They produce findings shown in the same cards as the reviewers' ones, and a few
automatic fixes applied to AI-written text before the author sees it."""

from __future__ import annotations

import re
from decimal import Decimal

from .i18n import tr
from .references import CITE_RE, cited_keys
from .sections import fold

GAP_MARK = "[LACUNA: evidência necessária]"
UNVERIFIED_MARK = "[NÃO VERIFICADO]"
# TODO only in capitals: "todo" is an ordinary word in Portuguese and Spanish. XXX, not XX: "século XX".
PLACEHOLDER = re.compile(r"\bTODO\b|\bTBD\b|\bX{3,}\b|(?i:\[citation needed\]|\[LACUNA[^\]]*\]|\[NÃO VERIFICADO\]|"
                         r"\[(?:inserir|incluir|completar|conferir|insertar|añadir|insert|add)\b[^\[\]]*\])")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
TERMINAL = (".", "!", "?", ":", ")", "]", '"', "”", "»", "*", "`", "$")
# "Pesquisas comprovam": what others found, the only claim a conclusion owes a source for.
OTHERS = re.compile(r"\b(?:estudos|pesquisas|trabalhos|literatura|autores|estudios|trabajos|investigaciones|studies|research|"
                    r"literature|authors)\b(?:\s+[^\W\d]+){0,3}?\s+(?:demonstr|mostr|indica|evidenci|show|suggest|suger|comprov|prov|"
                    r"apont|found|muestra|demuestra)", re.IGNORECASE)
CONSENSUS = re.compile(r"\b(?:é consenso|é sabido|sabe-se|es sabido|well known|widely accepted)\b", re.IGNORECASE)
# Sentences that assert evidence and therefore need support (pt/es/en).
CLAIM = re.compile(
    r"\b(estudos|pesquisas|trabalhos|literatura|autores|estudios|trabajos|investigaciones|studies|research|"
    r"literature|demonstr(?!ar\b)\w+|mostr(?!ar\b)\w+|indicam|indican|evidenci(?!ar\b)\w+|shows?|showed|demonstrat\w+|suggest\w*|"
    r"sugere\w*|comprov(?!ar\b)\w+|é consenso|é sabido|sabe-se|es sabido|well known|widely accepted)\b(?! futur| em andamento)|"
    # "é a região que mais publica": a comparison with everyone else
    r"\b(?:é|são|es|son|is|are)\s+(?:o|a|os|as|el|la|los|las|the)\s+(?:[^\W\d]+\s+){0,3}(?:que\s+(?:mais|menos|más)|(?:that|which)\s+\w+\s+(?:the\s+)?(?:most|least))\b",
    re.IGNORECASE)
# Sentences about the author's own work ("este trabalho descreve…", "we found…") need no citation.
OWN_WORK = re.compile(
    r"\b(n?est[ea]|presente|nosso|nossa)\s+(trabalho|estudo|artigo|pesquisa|trabajo|estudio|art[ií]culo)\b|"
    r"\b(this|our|the present)\s+(study|work|paper|article)\b|\b(we|nós|nosotros)\b|"
    r"\bse(?:ção|ções|cción|cciones|ctions?)\s+\d|\b(?:os|nossos|the|our|los|nuestros)\s+(?:resultados|dados|results|data|datos)\b",
    re.IGNORECASE)
NUMBER = re.compile(r"\b(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d)(?:[.,]\d+)?|\d+(?:[.,]\d+)*)(?:\s*%|\b)")
# a comma inside a number (45,3) does not end a clause
CLAUSE = re.compile(r"(?:;|,(?!\d)|(?<!\d),)(?![^\[]*\])|\b(?:enquanto|whereas|while|mientras)\b")
# not after "et al.", "Fig.", "cf."…, which are followed by "(" or a capital in the middle of a sentence
SENTENCE = re.compile(r"(?<=[.!?])(?<!\bal\.)(?<!\bcf\.)(?<!\bvs\.)(?<!\bex\.)(?<!\bp\.)(?<!\bpp\.)(?<!\b[Ff]ig\.)"
                      r"(?<!\b[Ee]q\.)(?<!\b[Tt]ab\.)(?<!\bDr\.)(?<!\bDra\.)(?<!\bProf\.)\s+(?=[*_]{0,2}[A-ZÁÉÍÓÚÂÊÔÃÕÇ\[(]|@\w)")


def finding(rule: str, excerpt: str, description: str, priority: str = "média", label: str = "Evidência insuficiente",
            action: str = "", edit: dict | None = None) -> dict:
    return {"role": "fundamentacao", "rule": rule, "excerpt": excerpt, "rotulo": label, "prioridade": priority,
            "descricao": description, "acao_sugerida": action, "edit": edit, "confianca": "alta"}


# ------------------------------------------------------------------ counting
KEYWORDS_LINE = re.compile(r"^[\W_]*(?:palavras[- ]?chaves?|palabras[- ]?claves?|key[- ]?words?|descritores|descriptores|"
                           r"unitermos)[\W_]*?[:.—–-].*$", re.I | re.M)


def without_keywords(text: str) -> str:
    return KEYWORDS_LINE.sub("", text)


def plain(text: str) -> str:
    """The text as a reader sees it: no citation keys, images, formulas, code or Markdown marks."""
    text = re.sub(r"```.*?```|\$\$.*?\$\$|!\[[^\]]*\]\([^)]*\)(?:\{[^}]*\})?|\[[^\[\]]*@[^\[\]]*\]", " ", text, flags=re.S)
    text = re.sub(r"\[([^\[\]]+)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\{[#.][^}]*\}|\\\w+\{[^}]*\}|^#{1,6} |^\s*[-*+] |[*_`|]", " ", text, flags=re.M)


def count_words(text: str) -> int:
    """Words as a word processor counts them ("guarda-chuva" and "45,3" are one each)."""
    return len(re.findall(r"[^\W_]+(?:[-'’.,/][^\W_]+)*", plain(text)))


# ------------------------------------------------------------------ numbers
def number_values(token: str) -> set[Decimal]:
    """What a written number can mean: "45,30" and "45.3" are the same; "1.300" is 1300 in Portuguese and 1.3 in
    English, so it is both."""
    token = re.sub(r"[\s\u00a0\u202f%]", "", token)
    marks = re.findall(r"[.,]", token)
    if not marks:
        forms = [token]
    elif len(set(marks)) == 2:  # 1.300,5 or 1,300.5: the last mark is the decimal one
        forms = [re.sub(r"[.,]", "", token[: (cut := max(token.rfind("."), token.rfind(",")))]) + "." + token[cut + 1:]]
    elif len(marks) > 1:
        forms = [re.sub(r"[.,]", "", token)]
    else:
        whole, _, decimals = token.replace(",", ".").partition(".")
        forms = [f"{whole}.{decimals}"] + ([whole + decimals] if len(decimals) == 3 and whole != "0" else [])
    return {Decimal(f) for f in forms}


def numbers_in(text: str) -> set[Decimal]:
    out: set[Decimal] = set()
    for token in NUMBER.findall(text):
        out |= number_values(token)
        if re.search(r"\d\s+\d", token):  # "10 300" may also be two numbers
            out |= {Decimal(p) for p in re.findall(r"\d+", token)}
    return out


# ------------------------------------------------------------------ citations written as plain text
_SURNAME = r"(?:(?:[A-ZÀ-Þ]\.[ -]?){1,3})?[A-ZÀ-Þ][\w'’-]+(?: (?:J[úu]nior|Filho|Neto|[A-ZÀ-Þ]\.)|, (?:[A-ZÀ-Þ]\.[ -]?)+)?"
_NAME = rf"(?:(?:[Dd][aeo]s?|[Dd]el|[Vv]an|[Vv]on|[Dd]i) )?{_SURNAME}"
# a citation never starts with a small "de": in "a pesquisa de Morrison (2018)" it belongs to the sentence
_NAMES = rf"(?:(?:D[aeo]s?|Del|Van|Von|Di) )?{_SURNAME}(?:(?:;|,| e| y| and| &|, and|, &) {_NAME})*(?:,? et al\.?)?"
# "Springer Nature", "University of California": only between parentheses, with a comma before the year
_INSTITUTION = (r"[A-ZÀ-Þ][\w'’-]+(?: (?:[A-ZÀ-Þ][\w'’-]+|d[aeo]s?|del?|la|of|for|the|and|e|y|contributors|"
                r"colaboradores)){1,7}")
_YEAR = r"(?:1[89]|20)\d{2}[a-z]?"
_PAGES = r"(?:, (?:pp?\.|s\.) ?[\d–-]+)?"
_LEAD = r"(?:(?:ver|veja|cf\.|see|vide|v[ée]ase|e\.g\.,?|p\. ex\.,?|por exemplo,|como em) )?"
_WORK = rf"(?:{_NAMES},?|{_INSTITUTION},) {_YEAR}{_PAGES}"
IN_PARENTHESES = re.compile(rf"\({_LEAD}{_WORK}(?:; {_WORK})*\)")
IN_SENTENCE = re.compile(rf"\b{_NAMES} \({_YEAR}{_PAGES}\)")
# "França (2018)" is a country and a date, not a citation
PLACES = set("brasil brazil argentina chile colombia mexico peru uruguai uruguay paraguai paraguay bolivia equador ecuador "
             "venezuela cuba espanha espana spain portugal franca francia france alemanha alemania germany italia italy "
             "inglaterra england europa europe china india japao japon japan canada holanda suecia sweden california "
             "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro enero febrero marzo "
             "mayo junio septiembre octubre noviembre diciembre january february march april may june july august "
             "september october november december".split())
LATEX_CITE = re.compile(r"\\(?:[a-z]*cite[a-z]*)\*?(?:\[[^\]]*\]){0,2}\{([^{}]+)\}", re.I)


def loose_citations(text: str) -> list[str]:
    """Citations typed as text, such as "(Souza et al., 2021)", "Souza (2021)" or \\cite{souza}: they are tied to
    no reference, so they reach neither the reference list nor any check."""
    found = [m for pattern in (IN_PARENTHESES, IN_SENTENCE, LATEX_CITE) for m in pattern.finditer(text)
             if pattern is not IN_SENTENCE or fold(m.group(0).split(" (")[0]) not in PLACES]
    return list(dict.fromkeys(m.group(0) for m in sorted(found, key=lambda m: m.start())))


def _same_work(names: str, year: str, refs: list[dict]) -> str | None:
    first = fold(re.split(r"[;,& ]", re.sub(r"^(?:d[aeo]s?|del|van|von|di) ", "", names.strip(), flags=re.I))[0])
    keys = [r["id"] for r in refs
            if str(((r.get("issued") or {}).get("date-parts") or [[None]])[0][0]) == year[:4]
            and first in fold(((r.get("author") or [{}])[0]).get("family") or "").split()]
    return keys[0] if len(keys) == 1 else None


def project_keys(citation: str, refs: list[dict]) -> list[str] | None:
    """The project references a loose citation stands for, or None when any of them is not there."""
    latex = LATEX_CITE.fullmatch(citation)
    if latex:
        keys = [k.strip() for k in latex.group(1).split(",")]
        return keys if set(keys) <= {r["id"] for r in refs} else None
    keys = [_same_work(m.group(1), m.group(2), refs)
            for m in re.finditer(rf"({_NAMES}),? \(?({_YEAR})", citation)]
    return keys if keys and all(keys) else None


def tie_citations(text: str, original: str, refs: list[dict]) -> tuple[str, list[str], list[str]]:
    """For text written by a model: loose citations that were not in the author's text become [@key] when they are
    a project reference; otherwise they are removed or, in the middle of a sentence, marked as not verified.
    Returns (text, removed, marked)."""
    removed, marked = [], []
    for cite in loose_citations(text):
        if cite in original:
            continue
        keys = project_keys(cite, refs)
        if keys and not IN_SENTENCE.fullmatch(cite):
            text = text.replace(cite, "[" + "; ".join("@" + k for k in keys) + "]")
        elif keys:
            text = text.replace(cite, f"@{keys[0]}")  # reads "Souza (2021)" when formatted
        elif IN_SENTENCE.fullmatch(cite):
            text = text.replace(cite, f"{cite} {UNVERIFIED_MARK}")
            marked.append(cite)
        else:
            text = re.sub(rf"[ \t]*{re.escape(cite)}", "", text)
            removed.append(cite)
    return text, removed, marked


# ------------------------------------------------------------------ rule 1 + 9: citation keys
def strip_unknown_keys(text: str, known: set[str]) -> tuple[str, list[str]]:
    """Remove citations of keys that are not in the project references (invented by a model)."""
    removed: list[str] = []

    def fix_bracket(m: re.Match) -> str:
        inner = m.group(1)
        parts = [p.strip() for p in inner.split(";")]
        keep = []
        for p in parts:
            km = CITE_RE.search(p)
            if km and km.group(1) not in known:
                removed.append(km.group(1))
            else:
                keep.append(p)
        return f"[{'; '.join(keep)}]" if keep else ""

    text = re.sub(r"\[([^\[\]]*@[^\[\]]*)\]", fix_bracket, text)

    def fix_bare(m: re.Match) -> str:
        if m.group(1) in known:
            return m.group(0)
        removed.append(m.group(1))
        return ""

    text = CITE_RE.sub(fix_bare, text)
    text = re.sub(r"[ \t]+([.,;:])", r"\1", text)
    return text, sorted(set(removed))


def citations_preserved(before: str, after: str) -> list[str]:
    """Rule 9: keys cited before an AI rewrite must still be cited after it."""
    return sorted(set(cited_keys(before)) - set(cited_keys(after)))


# ------------------------------------------------------------------ structural checks (from paper-maker)
def only_labels(text: str) -> bool:
    """Names, affiliations, e-mails: short lines, none of them with a sentence."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return all(len(line.split()) <= 15 and not re.search(r"[.!?…]\W*$", line) for line in lines) and \
        lines[-1].split()[-1][:1].isupper()


def ends_mid_sentence(body: str) -> bool:
    body = without_keywords(body)  # "Palavras-chave: a; b; c" ends an abstract without a full stop
    blocks = [b.strip() for b in re.split(r"\n\s*\n", body.strip()) if b.strip()]
    block = blocks[-1] if blocks else ""
    first = block.splitlines()[0].lstrip() if block else ""
    if not block or first.startswith(("```", "~~~", "|", "- ", "* ", "+ ", "+-", "+=", "!", ">", "#", "$$", "\\begin")):
        return False
    if re.match(r"\d+[.)]\s|[*_]*(?:tab(?:ela|la|le)|fig(?:ura|ure)|quadro|cuadro|gr[áa]fico|chart|fonte|fuente|source)\b\.?\s*\d*[*_]*\s*[-–—:.]",
                first, re.I):  # a numbered item, a caption
        return False
    return not block.rstrip().endswith(TERMINAL)


def empty_headings(md: str) -> list[str]:
    lines = md.splitlines()
    heads = [(i, len(m.group(1)), m.group(2)) for i, line in enumerate(lines) if (m := HEADING.match(line))]
    empty = []
    for k, (i, level, title) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        nxt_level = heads[k + 1][1] if k + 1 < len(heads) else 0
        if not "\n".join(lines[i + 1 : end]).strip() and not (nxt_level > level):
            empty.append(re.sub(r"\s*\{[#.-][^{}]*\}$", "", title))
    return empty


def sentences(text: str) -> list[str]:
    clean = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    out = []
    for para in re.split(r"\n\s*\n|\n(?=[ \t]*(?:[-*+]|\d+[.)])[ \t])", clean):  # each item of a list on its own
        para = " ".join(para.split())
        if para and not para.startswith(("#", "|", "!")):
            out += [s.strip() for s in SENTENCE.split(para) if s.strip()]
    return out


def unsupported_claims(text: str, material_text: str = "", numbers: bool = True) -> list[str]:
    """Rule 3: sentences asserting evidence (claim words or, with `numbers`, percentages and comparisons) without
    any citation.

    Numbers that also appear in the author's own material count as supported (their results)."""
    out = []
    mine = numbers_in(material_text)
    for s in sentences(text):
        if CITE_RE.search(s) or "[LACUNA" in s or OWN_WORK.search(s) or loose_citations(s):
            continue
        has_claim = bool(CLAIM.search(s))
        nums = [n.strip() for n in NUMBER.findall(s) if len(n.strip()) > 1]
        own = nums and all(number_values(n) & mine for n in nums)
        if has_claim or (numbers and nums and not own and re.search(r"%|\b(vezes|times|mais|menos|more|less)\b", s)):
            out.append(s)
    return out


def _shown(items: list[str], limit: int = 8) -> list[tuple[str, int]]:
    """The first ones, each with how many stay out of the list: said in the last one, never left out in silence."""
    return [(s, len(items) - limit if n == limit and len(items) > limit else 0) for n, s in enumerate(items[:limit], 1)]


def _more(n: int) -> str:
    return " " + tr("check_more", n=n) if n else ""


def check_section(text: str, kind: str, known_keys: set[str], material_text: str = "",
                  word_limit: int | None = None, intro_or_discussion: bool = False,
                  refs: list[dict] | None = None, typed_list: bool = False) -> list[dict]:
    """Findings for one section (no-LLM review and pre-approval check). With a reference list typed in the manuscript
    (typed_list), typed citations are looked up there instead (manuscript_checks)."""
    out: list[dict] = []
    for key in sorted(set(cited_keys(text)) - known_keys):
        out.append(finding("1", f"@{key}", tr("check_unknown", key=key), "alta",
                           "Erro", tr("check_unknown_do")))
    for s, more in _shown([] if typed_list else [s for s in sentences(text) if loose_citations(s)]):
        cites = loose_citations(s)
        ties = [(c, project_keys(c, refs or [])) for c in cites]
        hints = [f"{c}: use [{'; '.join('@' + k for k in keys)}]" for c, keys in ties if keys]
        out.append(finding("11", s[:160], tr("check_loose", cites="; ".join(cites)) + _more(more), "média", "Erro",
                           "; ".join(hints) or tr("check_loose_do")))
    if kind in ("intro", "discussion", "results") or intro_or_discussion:
        # the percentages of a results section are what the author found: they need no source
        claims = unsupported_claims(text, material_text, numbers=kind != "results")
        if kind == "results":  # "isso mostra que" is the author reading the own data
            claims = [s for s in claims if OTHERS.search(s) or CONSENSUS.search(s)]
        for s, more in _shown(claims):
            out.append(finding("3", s[:160], tr("check_claim") + _more(more),
                               "média", "Evidência insuficiente",
                               tr("check_claim_do")))
    if kind == "conclusion":
        for s, more in _shown([s for s in unsupported_claims(text, material_text, numbers=False) if OTHERS.search(s)]):
            out.append(finding("3", s[:160], tr("check_claim") + _more(more), "média", "Evidência insuficiente",
                               tr("check_claim_do")))
    for m in PLACEHOLDER.finditer(text):
        out.append(finding("5", m.group(0), tr("check_pending"), "baixa", "Imprecisão", tr("check_pending_do")))
    if text.strip() and ends_mid_sentence(text) and not only_labels(text):
        last = text.strip().splitlines()[-1]
        last = re.sub(r"^\S*\s+", "", last[-80:]) if len(last) > 80 else last  # not from the middle of a word
        out.append(finding("6", last, tr("check_cut"), "alta", "Erro"))
    for title in empty_headings(text):
        out.append(finding("7", title, tr("check_heading"), "média", "Estrutura"))
    if word_limit:
        words = count_words(without_keywords(text))
        if words > word_limit:
            out.append(finding("10", text.strip()[:60], tr("check_limit", n=words, limit=word_limit),
                               "baixa", "Estrutura", tr("check_limit_do")))
    return out


def check_numbers_against_fulltext(text: str, fulltexts: dict[str, str]) -> list[dict]:
    """Rule 4: a number in a sentence that cites @key must appear in that work's full text."""
    out = []
    for s in sentences(text):
        # Only the clause that carries the citation is attributed to the cited work
        # ("X found 45 [@x], while we found 30" → 30 is the author's own number).
        for clause in CLAUSE.split(s):
            keys = [k for k in cited_keys(clause) if k in fulltexts]
            plain = re.sub(r"\[[^\]]*\]", " ", clause)
            nums = [n for n in NUMBER.findall(plain) if len(n.strip()) > 1]
            if not keys or not nums:
                continue
            body = set().union(*(numbers_in(fulltexts[k]) for k in keys))
            missing = [n.strip() for n in nums if not number_values(n) & body]
            if missing:
                out.append(finding("4", s[:160], tr("check_number", numbers=", ".join(missing), keys=", ".join("@" + k for k in keys)), "média", "Imprecisão",
                                   tr("check_number_do", mark=UNVERIFIED_MARK)))
    return out
