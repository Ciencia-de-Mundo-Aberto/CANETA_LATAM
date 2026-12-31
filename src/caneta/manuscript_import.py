"""Mode A: an existing article → sections.

Accepted: .docx, .odt, .tex, .md/.txt, .rtf, or a .zip of a LaTeX project (main .tex + \\input/\\include
files + .bib + figures). pandoc converts to Markdown with metadata, so the title, authors and abstract
come from the document itself (\\title, \\author, the abstract environment; the Title/Abstract styles in
Word). The text is split at the main heading level (logic from lccv-paper-maker
draft_checks.parse_sections) and each section's kind is guessed from its title.

LaTeX specifics: \\cite/\\citep/\\citet become pandoc citations [@key]; .bib files in the project become
references (marked as uploaded, not verified); cross-references come back as \\ref{label}; equations stay
in LaTeX; the whole LaTeX source is kept in material/latex-source for the author's reference."""

from __future__ import annotations

import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from . import authors, config, from_pdf, import_report, ingest, latex_figures, references
from . import project as store
from .sections import fold, guess_kind

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FORMATS = {".md": "markdown", ".markdown": "markdown", ".txt": "markdown", ".docx": "docx", ".odt": "odt",
           ".tex": "latex", ".rtf": "rtf"}
MD_OUT = "markdown-raw_html-native_divs-native_spans-fenced_divs-bracketed_spans"
# pandoc renders \ref{x} as [\[x\]](#x){reference-type="ref" reference="x"}, or [2](#x){...} when it can
# number the target (e.g. a section): give the LaTeX back
PANDOC_REF = re.compile(r'\[(?:\\\[[^\]]*\\\]|[^\]]*)\]\(#[^)]*\)\{reference-type="(\w+)" reference="([^"]+)"\}')
MAIN_NAMES = ("main", "manuscript", "paper", "article", "artigo", "manuscrito", "ms")


class ImportError_(Exception):
    pass


@dataclass
class Part:
    title: str
    body: str
    label: str = ""  # {#sec:x} of the heading: \label{sec:x} in LaTeX, kept so \ref{sec:x} resolves on export


# ------------------------------------------------------------------ conversion
def _split_front_matter(text: str) -> tuple[dict, str]:
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end > 0:
            try:
                meta = yaml.safe_load(text[4:end]) or {}
            except yaml.YAMLError:
                meta = {}
            return (meta if isinstance(meta, dict) else {}), text[end + 5:]
    return {}, text


def _flat(value) -> str:
    """Metadata values may be strings, lists or nested pandoc structures."""
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(_flat(v) for v in value)
    if isinstance(value, dict):
        return " ".join(_flat(v) for v in value.values())
    return str(value).strip()


def to_markdown(path: Path, fig_dir: Path | None = None, log=None) -> tuple[dict, str]:
    """(metadata: title/author/abstract, markdown body). fig_dir gets the images: the ones inside a Word,
    ODT or RTF file, and the LaTeX figures drawn with TikZ, which are first turned into images (see
    latex_figures), since pandoc would drop them."""
    fmt = FORMATS.get(path.suffix.lower())
    if not fmt:
        raise ImportError_(f"formato não suportado: {path.suffix} (use .docx, .odt, .tex, .md ou um .zip LaTeX)")
    if fmt == "markdown":
        return _split_front_matter(path.read_text(encoding="utf-8", errors="replace"))
    import pypandoc

    source, prepared, tex = path, None, ""
    if fmt == "latex" and fig_dir is not None:
        tex =latex_figures.inline_inputs(path.read_text(encoding="utf-8", errors="replace"), path.parent)
        tex, _ = latex_figures.convert_figures(tex, fig_dir, log=log)
        prepared = path.parent / f"_caneta_{path.stem}.tex"  # next to the original: relative images still resolve
        prepared.write_text(tex, encoding="utf-8")
        source = prepared
    args, cwd = ["--wrap=none", "--standalone"], path.parent  # so \input{chapter} resolves next to the main file
    embedded = fmt != "latex" and fig_dir is not None
    if embedded:  # pandoc writes the final link (figures/media/image1.png): editing it later would shift table columns
        args, cwd = args + ["--extract-media=figures"], fig_dir
    try:
        out = pypandoc.convert_file(str(source.resolve()), MD_OUT, format=fmt, extra_args=args, cworkdir=str(cwd))
    finally:
        if prepared is not None:
            prepared.unlink(missing_ok=True)
    meta, body = _split_front_matter(out.replace("\r\n", "\n"))
    if embedded and (fig_dir / "figures").is_dir():
        shutil.copytree(fig_dir / "figures", fig_dir, dirs_exist_ok=True)
        shutil.rmtree(fig_dir / "figures")
    body = PANDOC_REF.sub(lambda m: f"\\{m.group(1)}{{{m.group(2)}}}", body)
    if tex:
        from .export import label_tables

        body = label_tables(body, tex)  # pandoc keeps table captions but drops their \label
        body = body.replace('width="\\\\linewidth"', 'width="100%"')  # LaTeX-only width → one Word also reads
    return meta, body


def find_main_tex(folder: Path) -> Path:
    candidates = []
    for p in folder.rglob("*.tex"):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "\\documentclass" in text:
            score = (2 if "\\begin{document}" in text else 0) + (1 if p.stem.lower() in MAIN_NAMES else 0)
            candidates.append((score, p.stat().st_size, p))
    if not candidates:
        raise ImportError_("o .zip não tem um .tex com \\documentclass")
    candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
    return candidates[0][2]


# ------------------------------------------------------------------ headings typed by hand
# many Word files have no heading styles: "INTRODUÇÃO" is a bold or capital paragraph like any other
SECTION_NAME = re.compile(
    r"resumo|resumen|abstract|summary|introduc(?:ao|cion|tion)|(?:referencial|marco) teorico|fundamentacao teorica|"
    r"revis(?:ao|ion) (?:da|de la|de) literatura|literature review|(?:materia(?:l|is|les|ls) (?:e|y|and) )?m[ea]t(?:odos?|hods?)|"
    r"metodologia|methodology|resultados?|results|(?:resultados?|results) (?:e|y|and) discuss?(?:ao|oes|ion|iones|ions)|"
    r"discuss?(?:ao|oes|ion|iones|ions)|conclus(?:ao|oes|ion|iones|ions)|consideracoes finais|consideraciones finales|"
    r"final remarks|limitac(?:oes|iones)|limitations|agradecimentos?|agradecimientos|acknowledge?ments|financiamento|"
    r"financia(?:cion|miento)|funding|conflitos? de interesses?|conflictos? de intere(?:s|ses)|conflicts? of interest|"
    r"refer(?:encias|ences)(?: bibliograficas)?|bibliogra(?:fia|phy)|anexos?|apendices?|appendi(?:x|ces)|"
    r"contribui(?:cao|coes) (?:de autoria|d[eo]s autores)|author contributions|contribuciones de los autores")
NUMBER = re.compile(r"^((?:\d+|[ivx]+|[A-H](?=\.\d))(?:\.\d+)*)\\?[.)]?\s*[-–—]?\s+", re.I)
LABEL = re.compile(r"^[*_]*(resumo|resumen|abstract)[*_]*\s*[:.–—-]+[*_]*\s+(?=\S)", re.I)
CAPTION = re.compile(r"(?:tabela|quadro|figura|grafico|imagem|mapa|fonte|tabla|cuadro|imagen|fuente|table|figure|chart|source)\b")
LONGEST_HEADING, LONGEST_TITLE = 90, 250


def _bare(line: str) -> str:
    return " ".join(re.sub(r"\\(?=\W)|[*_`]", "", line).split())


def headings_by_hand(md: str) -> tuple[str | None, str, int]:
    """(title, text with "#" on the headings, how many) for a text that has none marked. A paragraph is a heading
    when it is the usual name of a section; with two of those, so are the short ones written in the same way (all
    bold or all capitals). (None, md, 0) when the names are not there."""
    md_ = re.sub(r"(?m)^(\*{2,3}[^*\n]+\*{2,3})\\\n", r"\1\n\n", md)  # a bold line and the text under it, in one paragraph
    blocks = [b.strip("\n") for b in re.split(r"\n[^\S\n]*\n", md_) if b.strip()]  # tables need their indentation
    short = [len(b) <= LONGEST_HEADING and "\n" not in b and not _bare(b).endswith((".", ";", ",", ":")) for b in blocks]
    said = [NUMBER.sub("", _bare(b)).strip() if s else "" for b, s in zip(blocks, short, strict=True)]
    # the first time only: the name comes back in tables and in lists of what the article has
    names = [bool(SECTION_NAME.fullmatch(fold(t))) and not t[0].islower() and fold(t) not in map(fold, said[:i])
             for i, t in enumerate(said)]
    labels = [LABEL.match(b) for b in blocks]
    if sum(names) < 2:
        return None, md, 0
    first = next(i for i in range(len(blocks)) if names[i] or labels[i])

    def looks(b: str) -> str:
        text = _bare(b)
        return "bold" if re.fullmatch(r"(?:\*{2,3}[^*]+\*{2,3}\s*)+", b) else "capitals" if text.isupper() and len(text) > 3 else ""

    own = [_bare(b) for b, n in zip(blocks, names, strict=True) if n]
    form = {looks(b) for b, n in zip(blocks, names, strict=True) if n} - {""}
    capitals, numbered = all(t.isupper() for t in own), sum(bool(NUMBER.match(t)) for t in own) >= 2
    out, found = [], 0
    for i, b in enumerate(blocks):
        text = _bare(b)
        if names[i] or i > first and short[i] and looks(b) in form and re.search(r"[^\W\d_]{3}", b) and not CAPTION.match(fold(text)):
            number = NUMBER.match(text)
            deeper = "." in number.group(1) if number else not names[i] and (numbered or capitals and not text.isupper())
            out.append(("## " if deeper else "# ") + text)
            found += not deeper
        elif labels[i]:
            out += ["# " + labels[i].group(1), b[labels[i].end():]]
            found += 1
        else:
            out.append(b)
    title = _bare(blocks[0]) if first and len(blocks[0]) <= LONGEST_TITLE else None
    return title, "\n\n".join(out[1:] if title else out), found


# ------------------------------------------------------------------ splitting
def split(md: str) -> tuple[str | None, list[Part]]:
    """(document title or None, sections at the main heading level). Text before the first heading
    becomes an opening part only when it is not just the title."""
    lines = md.splitlines()
    heads, in_code = [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            in_code = not in_code
        m = None if in_code else HEADING.match(line)
        if m:
            ident = re.search(r"\{#([^\s}]+)", m.group(2))
            heads.append((i, len(m.group(1)), re.sub(r"\*\*|__|\{[^}]*\}", "", m.group(2)).strip(),
                          ident.group(1) if ident else ""))
    if not heads:
        return None, [Part("Texto", md.strip())] if md.strip() else []
    levels = sorted({h[1] for h in heads})
    title = None
    if len(levels) > 1 and sum(1 for h in heads if h[1] == levels[0]) == 1:
        main = levels[1]
        title = next(h[2] for h in heads if h[1] == levels[0])
    else:
        main = levels[0]
    parts = []
    first_main = next((i for i, lv, _, _ in heads if lv == main), len(lines))
    pre = "\n".join(line for line in lines[:first_main] if not (HEADING.match(line) and title and title in line)).strip()
    if pre:
        parts.append(Part("Abertura", pre))
    for k, (i, level, t, label) in enumerate(heads):
        if level != main:
            continue
        end = next((n for n, lv, _, _ in heads[k + 1:] if lv <= main), len(lines))
        parts.append(Part(t, "\n".join(lines[i + 1:end]).strip("\n"), label))
    return title, parts


ABSTRACT_NAME = re.compile(r"resumo|resumen|abstract|summary")


def _front_matter(parts: list[Part]) -> list[Part]:
    """The opening of a Word file often has who signs and then "Resumo" as a plain line: two different things."""
    if not parts or parts[0].title != "Abertura":
        return parts
    lines = parts[0].body.splitlines()
    at = next((i for i, line in enumerate(lines) if ABSTRACT_NAME.fullmatch(fold(_bare(line)).strip(" .:"))), None)
    if at is None or any(guess_kind(p.title) == "abstract" for p in parts[1:]):
        return parts
    before, abstract = "\n".join(lines[:at]).strip(), "\n".join(lines[at + 1:]).strip("\n")
    return ([Part("Abertura", before)] if before else []) + [Part(_bare(lines[at]).strip(" .:"), abstract)] + parts[1:]


# ------------------------------------------------------------------ import
ABSTRACT_TITLE = {"pt_BR": "Resumo", "es": "Resumen", "en": "Abstract"}


def language_of(text: str) -> str:
    """The language the article is written in, for the languages the app knows."""
    from .prepare import guess_language

    return {"pt": "pt_BR"}.get(code := guess_language(text[:20_000]), code)


def import_article(path: Path, lang: str = "auto", title: str | None = None) -> store.Project:
    path = Path(path)
    staging = None
    bibs: list[Path] = []
    fig_dir = Path(tempfile.mkdtemp(prefix="caneta-figs-"))
    try:
        if path.suffix.lower() == ".zip":
            staging = Path(tempfile.mkdtemp(prefix="caneta-latex-"))
            ingest.extract_zip(path, staging)
            source = find_main_tex(staging)
            bibs = sorted(staging.rglob("*.bib"))
        else:
            source = path
            bibs = sorted(p for p in path.parent.glob("*.bib")) if path.suffix.lower() == ".tex" else []
        meta, md = to_markdown(source, fig_dir)
        figures = sorted(p.relative_to(fig_dir).as_posix() for p in fig_dir.rglob("*") if p.is_file())
        md = md.replace(fig_dir.resolve().as_posix() + "/", "figures/")  # images live in <project>/figures
        by_hand, md_was_pdf = 0, False
        if source.suffix.lower() in (".docx", ".odt", ".rtf"):
            md, md_was_pdf = from_pdf.tidy(md)
        marked = any(map(HEADING.match, md.splitlines()))
        if marked:
            doc_title, parts = split(md)
        else:
            doc_title, md, by_hand = headings_by_hand(md)
            _, parts = split(md)
        name = title or _flat(meta.get("title")) or doc_title or path.stem
        if lang not in config.LANGS:
            lang = language_of(f"{name}\n{_flat(meta.get('abstract'))}\n{md}")
        proj = store.create(name, lang=lang, mode="A", structure="empty")
        if figures:
            shutil.copytree(fig_dir, proj.path / "figures", dirs_exist_ok=True)
        names = meta.get("author")
        people = [_flat(a) for a in (names if isinstance(names, list) else [names])] if names else []
        if source.suffix.lower() == ".tex":  # LaTeX also says affiliations, e-mails and ORCID iDs
            tex = latex_figures.inline_inputs(source.read_text(encoding="utf-8", errors="replace"), source.parent)
            people = authors.from_latex(tex) or people
        if people:
            proj.data["authors"] = authors.normalize(people)
            proj.save()
        abstract = _flat(meta.get("abstract"))
        if abstract and not any(p.title == "Abertura" for p in parts):
            proj.add_section(ABSTRACT_TITLE.get(lang, "Resumo"), "abstract", abstract + "\n")
        parts = _front_matter(parts)
        if not people and (opening := next((p for p in parts if p.title == "Abertura"), None)):
            people, opening.body = authors.from_opening(opening.body)
            if people:
                proj.data["authors"] = authors.normalize(people)
                proj.save()
            if not opening.body.strip():
                parts.remove(opening)
        has_abstract = any(guess_kind(p.title) == "abstract" for p in parts)
        for part in parts:
            if part.title == "Abertura" and has_abstract and not abstract:  # who signs, not what the article says
                proj.add_section("Abertura", "custom", part.body + "\n")
            elif part.title == "Abertura":
                body = (abstract + "\n\n" + part.body).strip() if abstract else part.body
                proj.add_section(ABSTRACT_TITLE.get(lang, "Resumo") if len(body) < 3000 else "Abertura",
                                 "abstract" if len(body) < 3000 else None, body + "\n")
            else:
                proj.add_section(part.title, None, part.body + "\n", label=part.label)
        added, broken = _import_bibs(proj, bibs)
        report = import_report.lost(source) | ({"bibs": len(broken)} if broken else {}) | \
            ({"headings": by_hand} if by_hand else {} if marked or not md.strip() else {"no_headings": 1}) | \
            ({"pdf": 1} if md_was_pdf else {})
        if report:  # shown until the author dismisses it
            proj.data["import_report"] = report
            proj.save()
        if staging is not None:
            shutil.copytree(staging, proj.path / "material" / "latex-source", dirs_exist_ok=True)
        proj.log("article_imported", source=path.name, sections=len(proj.sections), references=len(added),
                 main_tex=source.name if staging else None, figures=figures, lost=report)
        return proj
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(fig_dir, ignore_errors=True)


def _import_bibs(proj: store.Project, bibs: list[Path]) -> tuple[list[str], list[str]]:
    """(keys added, names of the .bib files that could not be read)."""
    keys: list[str] = []
    broken: list[str] = []
    for bib in bibs:
        try:
            refs, new = references.add(proj.references(), references.import_bibtex(bib))
        except Exception:  # noqa: BLE001 - a broken .bib must not stop the import
            broken.append(bib.name)
            continue
        proj.save_references(refs)
        keys += new
    return keys, broken
