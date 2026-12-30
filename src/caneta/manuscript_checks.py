"""Checks that need the whole manuscript, in plain code (no AI): a section is compared with the others.

Citations typed in Word against the typed reference list, numbers of the abstract against the body, sums of tables,
tables and figures that are not there, repeated words and paragraphs, acronyms, versions. Each finding quotes the
passage and asks the author to look; nothing is corrected. When a rule cannot tell, it stays quiet: a list whose
format it does not understand, for instance, reports no reference as uncited."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from . import grounding
from .grounding import NUMBER, finding, number_values, project_keys, sentences
from .i18n import tr
from .references import CITE_RE
from .sections import fold

REFERENCE_LIST = re.compile(r"(?:\d+[.)]?\s+)?(?:referencias?(?: bibliograficas)?|references|bibliografia|bibliography|"
                            r"obras citadas|works cited)\W*")  # a list typed in Word comes as a section
LIST_INSIDE = "#list"
# "Souza, A., & Lima, R. (2021). Título. Revista, 3(2), 1-9.": a name, a comma or initials, and a year
LIKE_ENTRY = re.compile(r"(?:[-*]\s+|\\?\[?\d{1,3}[.)\]\\]*\s+)?[A-ZÀ-Þ][\w'’ -]{1,40}(?:,| [A-Z]{1,3}[,.])(?=(?:.|\n){20,3000}$)"
                        r"(?=(?:.|\n)*(?:\b(?:1[89]|20)\d{2}\b|n\.d\.|s\.d\.))(?=(?:.|\n)*(?:https?://|doi|\d\(\d|\*|, \d+|v\. ?\d))")
YEAR = re.compile(r"\b(?:1[5-9]|20)\d{2}(?=[a-z]?\b)")
NO_DATE = re.compile(r"\b(?:s\.? ?d\.?|n\.? ?d\.?|\[s\. ?d\.\]|no prelo|em prelo|en prensa|in press|forthcoming)(?=\W|$)", re.I)
PARTICLES = re.compile(r"^(?:d[aeo]s?|del|van|von|di|la|el|ten|der) (?=\w)")
SMALL_WORDS = set("a o os as um uma e ou de do da dos das em no na nos nas que com por para pelo pela ao aos sem sob "
                  "sobre entre se como mas the of and or to in on at by for with from that than as an el la los las del "
                  "y en con una un su sus al".split())
PLACES = set("brasil brazil argentina chile colombia mexico peru uruguai uruguay paraguai paraguay bolivia equador ecuador "
             "venezuela cuba espanha espana spain portugal franca francia france alemanha alemania germany italia italy "
             "inglaterra england europa europe china india japao japon japan canada holanda suecia sweden california "
             "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro enero febrero marzo "
             "mayo junio septiembre octubre noviembre diciembre january february march april may june july august "
             "september october november december".split())


@dataclass
class Part:
    id: str
    title: str
    kind: str
    text: str


@dataclass
class Entry:
    text: str
    lead: str  # folded surname of the first author, or the institution
    years: set[str] = field(default_factory=set)


class Manuscript:
    def __init__(self, parts: list[Part], refs: list[dict] | None = None):
        self.parts, self.refs = parts, refs or []
        self.lists = [p for p in parts if REFERENCE_LIST.fullmatch(fold(p.title).strip()) and p.text.strip()]
        if not self.lists:  # a list with no heading of its own stays at the end of the section before it
            self.parts = [without for p in parts for without in self._cut_list(p)]
        ids = {p.id for p in self.lists}
        self.prose = [p for p in self.parts if p.id not in ids]
        self.body = [p for p in self.prose if p.kind != "abstract"]
        self.entries = [e for p in self.lists for e in read_list(p.text)]
        works = [w for p in self.prose for _, _, c in typed_citations(p.text) for w in cited_works(c)]
        lost = sum(not _in_list(self.entries, names, year) for names, year, _ in works)
        if lost > 8 and lost * 2 > len(works):  # most are "missing": it is the list that was not understood
            self.entries = []

    def _cut_list(self, part: Part) -> list[Part]:
        """The section without the list at its end (blanks, so that positions hold); the list goes to self.lists."""
        blocks = list(re.finditer(r"\S(?:.|\n(?!\s*\n))*", part.text))
        first = len(blocks)
        for i in range(len(blocks) - 1, -1, -1):
            if LIKE_ENTRY.match(blocks[i].group(0)):
                first = i
            elif first - i > 2:  # two blocks in a row that are not references: the list is over
                break
        if sum(bool(LIKE_ENTRY.match(b.group(0))) for b in blocks[first:]) < 8:
            return [part]
        last = max(i for i, b in enumerate(blocks) if LIKE_ENTRY.match(b.group(0)))
        start, end = blocks[first].start(), blocks[last].end()
        self.lists.append(Part(part.id + LIST_INSIDE, part.title, "custom", part.text[start:end]))
        blank = re.sub(r"[^\n]", " ", part.text[start:end])
        return [Part(part.id, part.title, part.kind, part.text[:start] + blank + part.text[end:])]

    @classmethod
    def of(cls, project) -> Manuscript:
        return cls([Part(s.id, s.title, s.kind, project.read_section(s.id)) for s in project.sections],
                   project.references())


# ------------------------------------------------------------------ small tools
def around(text: str, start: int, end: int, size: int = 160) -> str:
    """A passage of the section that contains text[start:end], on one line of the source."""
    left = max(text.rfind("\n", 0, start) + 1, start - size // 2)
    right = text.find("\n", end)
    right = min(len(text) if right < 0 else right, max(end, left + size))
    if left and text[left - 1].isalnum():  # not in the middle of a word
        left = min(start, next((i + 1 for i in range(left, start) if text[i] == " "), start))
    if right < len(text) and text[right].isalnum():
        right = max(end, text.rfind(" ", 0, right))
    return text[left:right].strip()


def without_tables(text: str) -> str:
    """Prose only, with the same positions: table lines, code and links become blanks."""
    def blank(m: re.Match) -> str:
        return re.sub(r"[^\n]", " ", m.group(0))

    text = re.sub(r"```.*?```|https?://\S+|\]\([^)]*\)|`[^`\n]*`|\{[^{}\n]*\}", blank, text, flags=re.S)
    text = re.sub(r"(?m)^[ \t]*[|+].*$", blank, text)
    return re.sub(r"(?ms)^ {2,}(?:-{3,}[ -]*)$.*?^ {2,}-{3,}[ -]*$(?!\n+ {2,}\S)|^ {2,}\S.*?(?: {3,}\S.*)?$", blank, text)


def _one(rule: str, excerpt: str, key: str, priority: str, label: str, do: str = "", **kw) -> dict:
    return finding(rule, excerpt, tr(key, **kw), priority, label, tr(do) if do else "")


def _some(items: list[dict], limit: int = 8) -> list[dict]:
    """The first ones; the last says how many stay out."""
    if len(items) > limit:
        items = items[:limit]
        items[-1]["descricao"] += grounding._more(len(items))
    return items


# ------------------------------------------------------------------ the typed reference list
def _lead(name: str) -> str:
    return PARTICLES.sub("", re.sub(r"[^\w '’-]+", " ", re.sub(r"^(?:[^\W\d_]\.[ -]?)+", "", fold(name))).strip())


def read_list(text: str) -> list[Entry]:
    entries: list[Entry] = []
    for block in re.split(r"\n\s*\n|\n(?=\s*(?:[-*+]|\[?\d{1,3}[.)\]])\s)", text):
        block = " ".join(re.sub(r"^\s*(?:[-*+>]|\\?\[?\d{1,3}[.)\]\\]+)\s+", "", block.strip()).split())
        bare = re.sub(r"[*_\\]+", "", block)
        if len(bare) < 25 or block.startswith(("#", "|", "<!--")):
            continue
        years = set(YEAR.findall(re.sub(r"https?://\S+", " ", bare)))
        if re.match(r"\W+", bare) and entries and block.startswith(("\\_", "_", "—", "---")):  # "______." is the same author
            lead = entries[-1].lead
        else:
            lead = _lead(re.split(r"[,.;(]", bare)[0])
        entries.append(Entry(bare, lead, years))
    return entries


def _same_name(cited: str, lead: str) -> bool:
    if not cited or not lead:
        return False
    return cited == lead or lead.startswith(cited + " ") or cited.startswith(lead + " ") or lead.endswith(" " + cited)


def _in_list(entries: list[Entry], names: list[str], year: str) -> list[Entry]:
    """Any of the names, when the year agrees: "WoS, Neubert (2020)" starts with what is not a name."""
    return [e for e in entries if any(_same_name(n, e.lead) for n in names) and year in e.years]


def cited_works(citation: str) -> list[tuple[list[str], str, str]]:
    """(names, year, as written) of each work of a typed citation."""
    out = []
    bare = re.sub(rf"^\({grounding._LEAD}|\)$", "", citation)
    for m in re.finditer(rf"([^\W\d_].*?),? \(?({grounding._YEAR})(?:{grounding._PAGES})(?:; |$)", bare):
        who = m.group(1)
        names = [who] if re.fullmatch(grounding._INSTITUTION, who) and not re.search(r" (?:e|y|and) ", who) else \
            re.split(r"[;,&]| e | y | and | et al", who)
        names = [_lead(n) for n in names]
        names = [n for n in names if not re.fullmatch(r"(?:\w\s*)?(?:\b\w\b\s*)*|junior|filho|neto", n)]  # initials are not names
        if names:
            out.append((names, m.group(2)[:4], m.group(0).strip("; ") + ")" * ("(" in m.group(0))))
    return out


def typed_citations(text: str) -> list[tuple[int, int, str]]:
    """(start, end, citation) of the citations typed as text, with positions."""
    found = [m for p in (grounding.IN_PARENTHESES, grounding.IN_SENTENCE) for m in p.finditer(text)]
    return sorted((m.start(), m.end(), m.group(0)) for m in found)


def against_the_list(ms: Manuscript, part: Part) -> list[dict]:
    """Each citation typed in this section, looked up in the typed list."""
    out, right, first = [], 0, ""
    seen = set()
    for start, end, cite in typed_citations(part.text):
        for names, year, written in cited_works(cite):
            same = _in_list(ms.entries, names, year) or \
                [e for e in ms.entries if _same_name(names[0], e.lead)]
            if any(year in e.years for e in same) or any(not e.years for e in same):
                right += 1
                first = first or part.text[start:end]
                continue
            place = not cite.startswith("(") and names[-1] in PLACES or " " in names[-1] and ";" not in cite  # (Porto Alegre, 2020)
            if written in seen or (place and not same):
                continue
            seen.add(written)
            quote = around(part.text, start, end)
            if same:
                years = ", ".join(sorted({y for e in same for y in e.years}))
                out.append(_one("12", quote, "check_list_year", "alta", "Inconsistência", "check_list_do",
                                cite=written, years=years))
                continue
            near = [e for e in ms.entries if year in e.years and SequenceMatcher(None, names[0], e.lead).ratio() >= 0.75]
            if near:
                out.append(_one("12", quote, "check_list_name", "alta", "Inconsistência", "check_list_do",
                                cite=written, entry=near[0].text[:80]))
            else:
                out.append(_one("12", quote, "check_list_missing", "alta", "Erro", "check_list_missing_do", cite=written))
    out = _some(out, 15)
    if right:
        ties = [project_keys(c, ms.refs) for _, _, c in typed_citations(part.text)] if ms.refs else []
        done = finding("11", first, tr("check_list_typed", n=right), "baixa", "Estrutura", tr("check_loose_do"))
        if any(ties):
            done["acao_sugerida"] = tr("check_list_tie", keys=", ".join(dict.fromkeys("@" + k for t in ties if t for k in t)))
        out.append(done)
    return out


def of_the_list(ms: Manuscript, part: Part) -> list[dict]:
    """The typed list itself: works nobody cites, works without a year, works listed twice."""
    out, uncited = [], []
    prose = fold("\n".join(p.text for p in ms.prose))
    mine = read_list(part.text)
    for e in mine:
        if not e.lead:
            continue
        years = "|".join(sorted(e.years)) or r"(?:1[5-9]|20)\d{2}|s\.? ?d\.?|n\.? ?d\.?"
        name = re.escape(e.lead)
        if not re.search(rf"\b{name}\b[^.\n]{{0,160}}?\b(?:{years})|\b{name}\b[^\n]{{0,160}}? et al\.[^\n]{{0,12}}\b(?:{years})", prose):
            uncited.append(e)
        if not e.years and not NO_DATE.search(e.text):
            out.append(_one("13", e.text[:120], "check_entry_year", "média", "Erro", "check_entry_do"))
    # half the list uncited means that the citations follow a format this check does not read ([12], notes)
    if len(uncited) * 2 <= len(mine):
        out += [_one("13", e.text[:120], "check_uncited", "média", "Inconsistência", "check_uncited_do") for e in uncited]
    for i, a in enumerate(mine):
        for b in mine[:i]:
            if a.lead == b.lead and a.years == b.years and SequenceMatcher(None, a.text, b.text).ratio() > 0.92:
                out.append(_one("13", a.text[:120], "check_entry_twice", "média", "Erro"))
                break
    return _some(out, 15)


# ------------------------------------------------------------------ numbers
SCALE = {"mil": 3, "thousand": 3, "milhao": 6, "milhoes": 6, "millon": 6, "millones": 6, "million": 6, "bilhao": 9,
         "bilhoes": 9, "billion": 9}


def _numbers(text: str) -> list[re.Match]:
    text = without_tables(CITE_RE.sub(lambda m: " " * len(m.group(0)), text))
    return [m for m in NUMBER.finditer(text)
            if not re.search(r"(?:v\.? ?|vers[ãa]o |versi[óo]n |version |[A-Z]-|\d[.,/]|[A-Za-z/][./]|n[.º°] ?)$", text[max(0, m.start() - 10):m.start()], re.I)
            and not re.match(r"[-./]\d", text[m.end():])]


def _decimals(token: str) -> int:
    m = re.search(r"[.,](\d+)\s*%?$", token)
    return len(m.group(1)) if m and len(m.group(1)) != 3 else 0


def abstract_numbers(ms: Manuscript, part: Part) -> list[dict]:
    """Numbers of the abstract that the body never gives, not even rounded."""
    body = "\n".join(p.text for p in ms.body)
    if part.kind != "abstract" or grounding.count_words(body) < 300:
        return []
    known = grounding.numbers_in(body)
    own = grounding.without_keywords(part.text)
    cites = [(a, b) for a, b, _ in typed_citations(own)]
    lost: dict[str, list[str]] = {}
    for m in _numbers(own):
        token = m.group(0).strip()
        if len(re.sub(r"\D", "", token)) < 2 or any(a <= m.start() < b for a, b in cites):
            continue
        scale = SCALE.get(fold((re.match(r"\s*([^\W\d]+)", own[m.end():]) or [None, ""])[1] or ""), 0)
        places = _decimals(token)
        values = number_values(token)
        if values & known or any(round(k, places) == v or (scale and round(k / 10**scale, places) == v)
                                 for v in values for k in known if k):
            continue
        lost.setdefault(around(own, m.start(), m.end()), []).append(token)
    return _some([_one("14", quote, "check_abstract_number", "alta", "Inconsistência", "check_abstract_number_do",
                       numbers=", ".join(ns)) for quote, ns in lost.items()])


def swapped_digits(ms: Manuscript, part: Part) -> list[dict]:
    """1.678 here and 1.687 everywhere else: the same number with two digits changed places."""
    def tokens(p: Part):
        for m in _numbers(p.text):
            token = m.group(0).strip()
            digits = re.sub(r"\D", "", token)
            if len(digits) >= 3 and "%" not in token and not YEAR.fullmatch(token):  # two shares may be alike
                yield m, token, digits, re.sub(r"\d", "0", token)

    count: Counter = Counter((t, d, shape) for p in ms.prose for _, t, d, shape in tokens(p))
    out, seen = [], set()
    for m, token, digits, shape in tokens(part):
        for i in range(len(digits) - 1):
            if digits[i] == digits[i + 1]:
                continue
            other = digits[:i] + digits[i + 1] + digits[i] + digits[i + 2:]
            twin = next((t for (t, d, s) in count if d == other and s == shape), None)
            # the rarer of the two is the suspect; three digits in common use need a clear majority
            mine, theirs = count[(token, digits, shape)], count[(twin, other, shape)] if twin else 0
            if twin and token not in seen and theirs > mine and (len(digits) > 3 or theirs >= 3):
                seen.add(token)
                out.append(_one("14", around(part.text, m.start(), m.end()), "check_swapped", "média", "Inconsistência",
                                "check_number_twice_do", a=token, b=twin, n=theirs))
    return _some(out)


SHARE = re.compile(r"(\d{1,3}(?:[.,]\d+)?) ?% \((?:n ?= ?)?(\d[\d.]*)\)|\b(\d[\d.]*) \((\d{1,3}(?:[.,]\d+)?) ?%\)")
EQUATION = re.compile(r"(?<![\d.,+*/=–-])(\d[\d.,]*(?:\s*[+−–-]\s*\d[\d.,]*)+)\s*=\s*(\d[\d.,]*\d|\d)(?!\s*[*/+×%\d])")


def shares(ms: Manuscript, part: Part) -> list[dict]:
    """"62,7% (583)", "39,86% (342)" and "22,84% (196)" in one paragraph: a count that does not fit the total
    the others agree on. And sums written out that are wrong."""
    out, text, at = [], without_tables(part.text), 0
    for para in text.split("\n"):
        pairs = []
        for m in SHARE.finditer(para):
            pct, n = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
            value, half = float(pct.replace(",", ".")), 0.5 * 10 ** -len((re.search(r"[.,](\d+)$", pct) or [0, ""])[1])
            digits = n.rstrip(".").replace(".", "")
            if value > half and digits.isdigit() and int(digits) >= 5:
                pairs.append((m, int(digits), 100 * (int(digits) - 1) / (value + half), 100 * (int(digits) + 1) / (value - half)))
        for m, _, low, high in pairs:
            rest = [p for p in pairs if p[0] is not m]
            a, b = max((p[2] for p in rest), default=0), min((p[3] for p in rest), default=0)
            if len(rest) >= 2 and a <= b and (high < a or low > b):
                out.append(_one("15", around(part.text, at + m.start(), at + m.end()), "check_share", "alta", "Inconsistência",
                                "check_number_twice_do", pair=m.group(0), n=len(rest), total=round((a + b) / 2)))
        at += len(para) + 1
    for m in EQUATION.finditer(text):
        terms = [min(number_values(t.rstrip(".,"))) if len(number_values(t.rstrip(".,"))) == 1 else max(number_values(t.rstrip(".,")))
                 for t in re.findall(r"\d[\d.,]*", m.group(1))]
        signs = [1] + [1 if s == "+" else -1 for s in re.findall(r"[+−–-]", m.group(1))]
        total = sum(s * t for s, t in zip(signs, terms, strict=False))
        if len(signs) == len(terms) and "+" in m.group(1) and total not in number_values(m.group(2).rstrip(".,")):
            out.append(_one("15", around(part.text, m.start(), m.end()), "check_equation", "alta", "Erro", "check_sum_do",
                            sum=m.group(0), total=f"{total:f}"))
    return _some(out)


def _cells(text: str) -> list[list[list[str]]]:
    """The tables of a section as rows of plain cells (pandoc reads them all: pipes, grids, dashes)."""
    if not re.search(r"^\s*[|+]?[ :]*-{2,}", text, re.M):
        return []
    import pypandoc

    def plain(node) -> str:
        if isinstance(node, dict):
            if node.get("t") in ("Space", "SoftBreak", "LineBreak"):
                return " "
            if node.get("t") == "Str":
                return node["c"]
            return plain(node.get("c", ""))
        return "".join(plain(n) for n in node) if isinstance(node, list) else ""

    try:
        tree = json.loads(pypandoc.convert_text(text, "json", format="markdown"))
    except (RuntimeError, OSError, ValueError):
        return []
    out = []

    def rows(raw) -> list[list[str]]:
        return [[plain(cell[4]) for cell in row[1]] for row in raw]

    def walk(blocks) -> None:
        for b in blocks:
            if b.get("t") == "Table":
                _, _, _, head, bodies, foot = b["c"]
                out.append(rows(head[1]) + [r for body in bodies for r in rows(body[2]) + rows(body[3])] + rows(foot[1]))
            elif b.get("t") in ("Div", "Figure", "BlockQuote"):
                inner = b["c"][-1] if b["t"] != "BlockQuote" else b["c"]
                walk([x for x in inner if isinstance(x, dict)])

    walk(tree["blocks"])
    return out


def _value(cell: str):
    """(value, decimal places) of a cell that is only a number, else None."""
    cell = cell.strip().strip("*")
    if not re.fullmatch(r"\d[\d.,\u00a0 ]*%?", cell):
        return None
    values = number_values(cell.replace(" ", ""))
    return max(values), _decimals(cell)


def tables(ms: Manuscript, part: Part) -> list[dict]:
    """Columns that do not add up to their total row; and, without one, a sum that misses by little the number the
    section gives."""
    out, sums, said = [], [], set()
    for table in _cells(part.text):
        body = [r for r in table if any(_value(c) for c in r[1:])]
        if len(body) < 3 or any("subtotal" in fold(" ".join(r)) for r in table):
            continue
        totals = [r for r in body if re.match(r"(?:total|totais|totales|soma|suma|sum)\b", fold(r[0]))]
        lines = [r for r in body if r not in totals]
        for col in range(1, max(len(r) for r in body)):
            values = [_value(r[col]) if col < len(r) else None for r in lines]
            if any(v is None and re.search(r"\d", r[col] if col < len(r) else "") for v, r in zip(values, lines, strict=True)):
                continue  # "12 (3%)", "1–5": not a column of numbers
            values = [v for v in values if v]
            if len(values) < 2:
                continue
            total, places = sum(v for v, _ in values), max(d for _, d in values)
            stated = _value(totals[0][col]) if len(totals) == 1 and col < len(totals[0]) else None
            if stated:
                said.add(stated[0])
                if abs(total - stated[0]) > (float(0.5 * 10**-places) * (len(values) + 1) if places else 0):
                    out.append(_one("15", lines[0][0].strip()[:80] or totals[0][0], "check_table_sum", "alta", "Inconsistência",
                                    "check_sum_do", total=totals[0][col].strip(), sum=f"{total:f}", col=col + 1))
            elif not totals and not places and total >= 20:
                sums.append((total, lines[0][0].strip()[:80]))
    text = re.sub(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b", " ", without_tables(part.text))
    said |= {v for m in _numbers(text) if "%" not in m.group(0) and not YEAR.fullmatch(m.group(0).strip())
             for v in number_values(m.group(0))}
    for total, first in sums:
        near = [n for n in said if 0 < abs(n - total) <= max(1, float(total) * 0.02)]
        if near and total not in said:
            out.append(_one("15", first, "check_table_near", "média", "Inconsistência", "check_sum_do",
                            sum=f"{total:f}", other=f"{near[0]:f}"))
    return [f for f in out if grounding.fold(f["excerpt"]) and f["excerpt"] in " ".join(part.text.split())] or out


# ------------------------------------------------------------------ tables and figures the text mentions
FLOATS = {"tab": r"[Tt]ab(?:ela|la|le|\.)", "fig": r"[Ff]ig(?:ura|ure|\.)", "chart": r"[Gg]r[áa]fico|[Cc]hart"}


def _floats(ms: Manuscript) -> tuple[dict[str, dict[str, tuple[Part, re.Match]]], dict[str, set[str]]]:
    """What the text mentions and what the manuscript has: a caption with the number, or enough tables and images."""
    mentions: dict[str, dict] = {k: {} for k in FLOATS}
    there: dict[str, set[str]] = {k: set() for k in FLOATS}
    count = Counter()
    for p in ms.prose:
        for kind, word in FLOATS.items():
            for m in re.finditer(rf"\b(?:{word})s? (\d{{1,2}})(?![\d.,]\d)", p.text):
                line = p.text[p.text.rfind("\n", 0, m.start()) + 1:m.start()]
                after = p.text[m.end():m.end() + 3]
                if re.fullmatch(r"[\s*_:>|]*(?:!\[)?[\s*_]*", line) and re.match(r"[\s*_]*[-–—:.]", after) or line.endswith("!["):
                    there[kind].add(m.group(1))
                else:
                    mentions[kind].setdefault(m.group(1), (p, m))
        count["tab"] += len(_cells(p.text))
        count["fig"] += len(re.findall(r"!\[", p.text))
    for kind in ("tab", "fig"):
        there[kind] |= {str(n) for n in range(1, count[kind] + 1)}
    if count["fig"] > len(there["fig"] & set(mentions["fig"])):  # a chart is an image too
        there["chart"] |= {str(n) for n in range(1, count["fig"] + 1)}
    return mentions, there


def missing_floats(ms: Manuscript, part: Part) -> list[dict]:
    out = []
    mentions, there = _floats(ms)
    for kind, numbers in mentions.items():
        lost = [(p, m) for n, (p, m) in numbers.items() if n not in there[kind]]
        here = [m for p, m in lost if p.id == part.id]
        if here:
            out.append(_one("16", around(part.text, here[0].start(), here[0].end()), "check_float", "alta", "Erro",
                            "check_float_do", what=", ".join(m.group(0) for m in here)))
    labels = set(re.findall(r"#([\w:.-]+)|\\label\{([^}]+)\}", "\n".join(p.text for p in ms.parts)))
    known = {a or b for a, b in labels}
    if known:
        for m in re.finditer(r"\\ref\{((?:tab|fig|tbl):[^}]+)\}", part.text):
            if m.group(1) not in known:
                out.append(_one("16", around(part.text, m.start(), m.end()), "check_float", "alta", "Erro", "check_float_do",
                                what=m.group(1)))
    return out


# ------------------------------------------------------------------ words and paragraphs
REPEATED = re.compile(r"\b([^\W\d_]{2,})[ \u00a0]+(\1)\b", re.I)
MAY_REPEAT = {"that", "had", "muito", "bem", "mais", "nos", "tal", "blah", "ha", "se"}
# "e não apenas da O contraste entre": two sentences glued by a piece that was lost
CUT_INSIDE = re.compile(r"\b(?:de|d[ao]s?|em|n[ao]s?|e|que|com|para|por|pel[ao]s?|of|the|and|with|to|del|y|con)[ \n]"
                        r"(?:Os?|As|El|L[ao]s|Est[ea]s?|Ess[ea]s?|The|This|These|Em|No|Na|In)[ \n][a-zà-ÿ]{3,}")
LONG = 70  # words of one sentence


def words_and_paragraphs(ms: Manuscript, part: Part) -> list[dict]:
    out, text = [], without_tables(part.text)
    for m in REPEATED.finditer(text):
        a, b = m.group(1), m.group(2)
        if fold(a) in MAY_REPEAT or b[0].isupper():  # "Duran Duran", "a de De Filippo"
            continue
        out.append(_one("17", around(part.text, m.start(), m.end(), 100), "check_repeated", "média", "Erro", word=f"{a} {b}"))
    out = _some(out)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    for i, block in enumerate(blocks[:-1]):  # the last one has a check of its own
        if block.startswith(("#", "|", "!", "-", "*", ">", "$", "\\", ":")) or blocks[i + 1].startswith(("$$", "\\begin", "- ", "* ", "1")):
            continue
        last = re.search(r"([^\W\d_]+)$", block)
        if last and fold(last.group(1)) in SMALL_WORDS and len(block.split()) > 5:
            out.append(_one("6", block.splitlines()[-1][-80:].strip(), "check_cut_paragraph", "alta", "Erro"))
    for m in CUT_INSIDE.finditer(text):
        out.append(_one("6", around(part.text, m.start(), m.end(), 100), "check_cut_middle", "alta", "Erro"))
    if part.kind != "abstract":
        out += _some(_same_paragraph(ms, part, blocks))
    for s in sentences(text):
        n = grounding.count_words(re.sub(r"\([^()]*\d{4}[^()]*\)", " ", s))
        if n > LONG and ";" not in s:
            out.append(_one("17", s[:160], "check_long", "baixa", "Clareza", "check_long_do", n=n))
    return out


def _shingles(block: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", fold(block))
    return {tuple(words[i:i + 3]) for i in range(len(words) - 2)} if len(words) >= 15 else set()


def _same_paragraph(ms: Manuscript, part: Part, blocks: list[str]) -> list[dict]:
    out, before = [], []
    for p in ms.body:
        if p.id == part.id:
            break
        before += [(p.title, s) for b in re.split(r"\n\s*\n", without_tables(p.text)) if (s := _shingles(b))]
    for block in blocks:
        mine = _shingles(block)
        if not mine or block.startswith(">"):
            continue
        twin = next((title for title, s in before if len(mine & s) >= 0.8 * min(len(mine), len(s))), None)
        if twin is not None:
            out.append(_one("17", block.splitlines()[0][:160], "check_same_paragraph", "alta", "Erro", where=twin))
        before.append((part.title, mine))
    return out


# ------------------------------------------------------------------ acronyms and versions
KNOWN = set("""IA AI PDF DOI ISSN ISBN ORCID URL HTML XML CSV JSON API USB CD DVD GPS DNA RNA HIV AIDS COVID SARS EUA USA UK
EU UE ONU UN UNESCO OMS WHO OCDE OECD CNPJ CPF CEP BR SP RJ MG RS SC PR BA PE CE AL PA AM DF GO MT MS ES SE PB RN PI MA TO
RO RR AC AP CEO PIB GDP TV PC OK CC BY NC ND SA GPL AGPL MIT ISO ABNT NBR APA IEEE NASA IBGE IBM ACM PLOS SPSS SQL PHP PNG JPG JPEG
SVG ZIP US LA GNU PCR ATP NMR AND NOT OR PH UTF ASCII HTTP HTTPS GB MB TB KB VS ID UTC GMT LTDA PHD MSC""".split())
ACRONYM = re.compile(r"(?<![\w@/#.-])([A-Z][A-Z0-9]{1,6})(?:s)?(?![\w/-]|\.\w)")
ROMAN = re.compile(r"[IVXLCDM]+")


def acronyms(ms: Manuscript, part: Part) -> list[dict]:
    """Acronyms the manuscript never spells out, in the section that uses each one first."""
    def used(p: Part) -> dict[str, re.Match]:
        text = grounding.PLACEHOLDER.sub(lambda m: " " * len(m.group(0)), without_tables(p.text))
        text = grounding.IN_PARENTHESES.sub(lambda m: " " * len(m.group(0)), text)
        text = grounding.IN_SENTENCE.sub(lambda m: " " * len(m.group(0)), text)
        text = re.sub(r"(?m)^#+ .*$|^[^a-z\n]+$|\[[^\[\]]*@[^\[\]]*\]", lambda m: " " * len(m.group(0)), text)
        found: dict[str, re.Match] = {}
        for m in ACRONYM.finditer(text):
            if m.group(1) not in KNOWN and not ROMAN.fullmatch(m.group(1)) and not re.search(r"\d", m.group(1)):
                found.setdefault(m.group(1), m)
        return found

    whole = "\n".join(p.text for p in ms.prose)
    listed = {w.upper() for e in ms.entries for w in e.lead.split()}
    before = set()
    for p in ms.prose:
        if p.id == part.id:
            break
        before |= set(used(p))

    def explained(a: str) -> bool:
        a = re.escape(a)
        return bool(re.search(rf"\((?:[^()\n]{{0,40}}[;,:] ?)?[\"“*_]*{a}s?\b[^()\n]{{0,60}}\)|\b{a}s?\b[*_]* ?\([^()\d\n]{{8,}}\)|"
                              rf"\b{a}\b[*_]* ?(?:[—–:=]| - |---?) ?[A-ZÀ-Þ][^\W\d_]+ \w+|\w{{4,}} ?(?:[—–]| - |---?) ?{a}\b|"
                              rf"\bsiglas? (?:em ingl[êe]s )?(?:de |para )?[^.\n]{{0,30}}\b{a}\b", whole))

    lost = [(a, m) for a, m in used(part).items() if a not in before and a not in listed and not explained(a)]
    if not lost:
        return []
    return [_one("18", around(part.text, lost[0][1].start(), lost[0][1].end()), "check_acronym", "baixa", "Clareza",
                 "check_acronym_do", what=", ".join([a for a, _ in lost][:12]) + ("…" if len(lost) > 12 else ""))]


VERSION = re.compile(r"(?:\bvers(?:ão|ões|ión|iones|ions?)\b(?: \w+){0,4}? (?:é |is |es )?(?:a |the |la )?|\bv\.? ?)(\d+(?:\.\d+)+)", re.I)


def versions(ms: Manuscript, part: Part) -> list[dict]:
    """The same software under different versions: 0.1.2 in one section, 0.1.8 in another."""
    texts = [(p, without_tables(p.text)) for p in ms.parts]
    families = {m.group(1).rsplit(".", 1)[0] for _, t in texts for m in VERSION.finditer(t) if m.group(1).count(".") >= 2}
    out = []
    for family in sorted(families):
        same = [(p, m) for p, t in texts for m in re.finditer(rf"(?<![\w.])({re.escape(family)}\.\d+)(?![\w.]*\d)", t)]
        here = [m for p, m in same if p.id == part.id]
        if here and len({m.group(1) for _, m in same}) > 1:
            by_section: dict[str, list[str]] = {}
            for p, m in same:
                by_section.setdefault(p.title, []).append(m.group(1))
            where = "; ".join(f"{', '.join(dict.fromkeys(v))} ({title})" for title, v in by_section.items())
            out.append(_one("19", around(part.text, here[0].start(), here[0].end()), "check_version", "média", "Inconsistência",
                            "check_version_do", what=where))
    return out


# ------------------------------------------------------------------ dates and strong words
MONTHS = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro enero febrero marzo mayo " \
         "junio julio septiembre octubre noviembre diciembre january february march april may june july august september " \
         "october november december".split()
COLLECTED = re.compile(r"\b(?:colet\w+|recolec\w+|recolh\w+|collect\w+|buscas?|b[úu]squedas?|search\w*|levantamento)\b", re.I)
WHEN = re.compile(rf"\b({'|'.join(MONTHS)})(?: (?:de|of))?,? ((?:19|20)\d{{2}})\b", re.I)
CERTAIN = re.compile(r"\b(?:provam?|prova-se|fica provado|provou|comprovam?|comprovou|demuestran? sin duda|prueban?|proves?|proved|"
                     r"sem (?:sombra de )?d[úu]vida|sin duda|undoubtedly|inequ[íi]voc\w+|unequivocal\w*|definitivamente|definitively)\b", re.I)


def dates_and_words(ms: Manuscript, part: Part) -> list[dict]:
    def collected(p: Part) -> list[tuple[str, str]]:
        return [(s, f"{w.group(1).lower()} {w.group(2)}") for s in sentences(p.text)
                if COLLECTED.search(s) and not CITE_RE.search(s) and not typed_citations(s) for w in WHEN.finditer(s)]

    out = []
    mine, before = collected(part), []
    for p in ms.prose:
        if p.id == part.id:
            break
        before += [(d, p.title) for _, d in collected(p)]
    if mine and before and not {d for _, d in mine} & {d for d, _ in before}:
        out.append(_one("20", mine[0][0][:160], "check_dates", "média", "Inconsistência", "check_number_twice_do",
                        here=mine[0][1], there=f"{before[0][0]} ({before[0][1]})"))
    if part.kind in ("abstract", "discussion", "conclusion"):
        for s in sentences(part.text):
            m = CERTAIN.search(s)
            if m and not grounding.OTHERS.search(s) and not CITE_RE.search(s) and not typed_citations(s) and not re.search(r"\b(?:não|no|not|nem|sem que)\b[^.]{0,20}$", s[:m.start()], re.I):
                out.append(_one("21", s[:160], "check_certain", "média", "Exagero", "check_certain_do", word=m.group(0)))
    return out


CHECKS = (abstract_numbers, swapped_digits, shares, tables, missing_floats, words_and_paragraphs, acronyms, versions, dates_and_words)


def check(ms: Manuscript, section_id: str) -> list[dict]:
    """The findings of one section, seen with the rest of the manuscript."""
    part = next(p for p in ms.parts if p.id == section_id)
    if not part.text.strip():
        return []
    if part in ms.lists:
        return of_the_list(ms, part) + versions(ms, part)
    out = against_the_list(ms, part) if ms.entries else []
    out += [f for p in ms.lists if p.id == section_id + LIST_INSIDE for f in of_the_list(ms, p)]
    for rule in CHECKS:
        out += rule(ms, part)
    return out
