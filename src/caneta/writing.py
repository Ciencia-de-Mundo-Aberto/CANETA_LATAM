"""What the AI does with a section besides reviewing it.

- suggest_sources and compare_table show the author what the sources say, with passages the program found in
  them. They write nothing.
- The other actions exist only in assisted mode and return a PROPOSAL (never write the section): the author sees
  a diff and accepts or discards it. Every proposal goes through the grounding rules first: invented citation
  keys are removed, dropped citations are reported, numbers are checked."""

from __future__ import annotations

import difflib
import html
import re
from dataclasses import dataclass, field

from . import evidence, grounding, prompts, references, semantic
from .i18n import tr
from .llm.base import NoLLM, NullProvider, Provider
from .project import Project, now, read_json, write_json
from .review.anchoring import clean_edit, cut_quotes

POLISH_SCHEMA = {"texto": "a seção revisada, em Markdown, sem o título", "notas": "o que mudou, em poucas linhas"}
ENRICH_SCHEMA = {"texto": "a seção inteira com as citações, em Markdown, sem o título",
                 "notas": "onde e por que citou cada referência"}
COMPARE_SCHEMA = {"paragrafo": "parágrafo de comparação com citações [@chave]", "notas": "observações"}
SOURCES_SCHEMA = {"sugestoes": [{"frase": "frase copiada LITERALMENTE da seção", "chave": "chave da referência",
                                  "trecho": "trecho copiado LITERALMENTE da base dessa referência",
                                  "relacao": "apoia | contraria | contexto",
                                  "porque": "por que o trecho interessa a essa frase, em uma frase"}]}
TABLE_SCHEMA = {"linhas": [{"assunto": "o que está sendo comparado, em poucas palavras",
                            "meu_trecho": "trecho copiado LITERALMENTE da seção do autor, com o resultado",
                            "chave": "chave do trabalho", "trecho_fonte": "trecho copiado LITERALMENTE do trabalho",
                            "pergunta": "o que o autor precisa conferir para a comparação valer"}]}
EDIT_SCHEMA = {"edits": [{"find": "trecho exato", "replace": "texto novo", "justificativa": "por quê"}],
               "notas": "observações"}


@dataclass
class Proposal:
    kind: str
    section_id: str
    original: str
    proposed: str
    notes: str = ""
    warnings: list[str] = field(default_factory=list)
    edits: list[dict] = field(default_factory=list)
    provider: str = ""
    model: str = ""
    review: dict | None = None  # {"number", "group"} when the proposal fixes a review finding

    def as_dict(self) -> dict:
        return self.__dict__.copy()


class WritingError(Exception):
    pass


def _require_llm(provider: Provider) -> None:
    if isinstance(provider, NullProvider):
        raise NoLLM("Esta ação usa IA. No modo sem IA, escreva o texto você mesmo; a busca de citações e a "
                    "revisão de fundamentação continuam disponíveis.")


def _run(project: Project, provider: Provider, purpose: str, section_id: str, prompt: str, schema: dict,
         on_log=None) -> dict:
    res = provider.complete(prompt, schema=schema, on_log=on_log)
    project.log_ai(purpose, provider.name, provider.model, prompt, res.ok, section_id, res.duration_s,
                   url=getattr(provider, "base_url", None))
    if not res.ok:
        raise WritingError(res.error or "falha na IA")
    return res.data or {}


def _ground(project: Project, original: str, proposed: str) -> tuple[str, list[str]]:
    """Strip invented citation keys and report citations that were dropped."""
    refs = project.references()
    proposed, loose, marked = grounding.tie_citations(proposed, original, refs)
    proposed, removed = grounding.strip_unknown_keys(proposed, {r["id"] for r in refs})
    warnings = []
    if removed or loose:
        warnings.append(tr("citations_removed", cites=", ".join(["@" + k for k in removed] + loose)))
    if marked:
        warnings.append(tr("citations_marked", cites="; ".join(marked)))
    lost = grounding.citations_preserved(original, proposed)
    if lost:
        warnings.append("A proposta removeu citações que existiam: " + ", ".join("@" + k for k in lost)
                        + ". Confira antes de aceitar.")
    gone = _structure_lost(original, proposed)
    if gone:
        warnings.append("A proposta removeu elementos de estrutura: " + "; ".join(gone)
                        + ". Recoloque-os ao ajustar o texto final, ou descarte a proposta.")
    return proposed.strip() + "\n", warnings


def _structure_lost(original: str, proposed: str) -> list[str]:
    """Subheadings, cross-references and figures present before but not after (AI rewrites drop them)."""
    def heads(t: str) -> list[str]:
        return [re.sub(r"\s*\{[^}]*\}\s*$", "", h).strip() for h in re.findall(r"^#{2,6} (.+)$", t, re.M)]

    out = [f"subtítulo “{h}”" for h in heads(original) if h not in heads(proposed)]
    out += [f"\\ref{{{r}}}" for r in dict.fromkeys(re.findall(r"\\ref\{([^}]+)\}", original))
            if f"\\ref{{{r}}}" not in proposed]
    out += [f"figura {f}" for f in re.findall(r"\{#(fig:[^\s}]+)", original) if f"#{f}" not in proposed]
    return out


def polish(project: Project, section_id: str, provider: Provider, extra: str = "", on_log=None) -> Proposal:
    _require_llm(provider)
    sec = project.section(section_id)
    text = project.read_section(section_id)
    if not text.strip():
        raise WritingError("a seção está vazia: escreva algo (pode ser em tópicos) antes de formatar")
    prompt = prompts.render("polish", section_title=sec.title, out_lang=prompts.out_lang(project.lang),
                            section_text=text, extra=f"\nInstrução extra do autor: {extra}" if extra else "")
    data = _run(project, provider, "polish", section_id, prompt, POLISH_SCHEMA, on_log)
    proposed, warnings = _ground(project, text, str(data.get("texto") or ""))
    if not proposed.strip():
        raise WritingError("a IA devolveu um texto vazio")
    return Proposal("polish", section_id, text, proposed, str(data.get("notas") or ""), warnings,
                    provider=provider.name, model=provider.model)


def enrich_intro(project: Project, section_id: str, provider: Provider, keys: list[str], max_new: int = 3,
                 on_log=None) -> Proposal:
    """Insert citations ONLY from the selected references (found by the MCP search). References without an
    abstract (e.g. from an imported .bib) are completed first from open sources; the AI then gets, for each
    one, the best basis available: abstract, full-text excerpts, the page text, or only the title."""
    from . import discovery

    _require_llm(provider)
    keys = [k for k in keys if k in {r["id"] for r in project.references()}]
    if not keys:
        raise WritingError("selecione ao menos uma referência")
    try:
        discovery.complete_references(project, keys, fulltext=True, log=on_log)
    except Exception as exc:  # noqa: BLE001 - offline or a source down: cite with what there is
        if on_log:
            on_log(f"Não foi possível completar as referências: {exc}")
    refs = {r["id"]: r for r in project.references()}
    chosen = [refs[k] for k in keys]
    text = project.read_section(section_id)
    lines = []
    for r in chosen:
        kind, basis = discovery.reference_context(project, r, 900, text)
        lines.append(f"- [@{r['id']}] {references.label(r)}\n  {kind}: {basis}")
    block = "\n".join(lines)
    prompt = prompts.render("enrich_intro", out_lang=prompts.out_lang(project.lang), references=block,
                            max_new=max_new, section_text=text or "(seção vazia: escreva um parágrafo curto)")
    data = _run(project, provider, "enrich_intro", section_id, prompt, ENRICH_SCHEMA, on_log)
    proposed, warnings = _ground(project, text, str(data.get("texto") or ""))
    outside = [k for k in references.cited_keys(proposed) if k not in keys and k not in references.cited_keys(text)]
    if outside:
        warnings.append("Citou referências fora da seleção: " + ", ".join("@" + k for k in outside))
    return Proposal("enrich", section_id, text, proposed, str(data.get("notas") or ""), warnings,
                    provider=provider.name, model=provider.model)


# ------------------------------------------------------------------ sources and comparison: the author writes
def _board_file(project: Project, section_id: str, name: str):
    return project.path / "reviews" / section_id / f"{name}.json"


def board(project: Project, section_id: str, name: str) -> dict | None:
    """The last result of suggest_sources ("fontes") or compare_table ("comparacao") for a section."""
    data = read_json(_board_file(project, project.section(section_id).id, name))
    return data if isinstance(data, dict) else None


def _save_board(project: Project, section_id: str, name: str, provider: Provider, **data) -> dict:
    data = {"created_at": now(), "provider": provider.name, "model": provider.model, **data}
    write_json(_board_file(project, section_id, name), data)
    return data


def suggest_sources(project: Project, section_id: str, provider: Provider, keys: list[str], on_log=None) -> dict:
    """Passages of the selected references that support or contradict sentences of the section. Nothing is
    written in the section, and only passages found in the source are kept (see evidence)."""
    from . import discovery

    _require_llm(provider)
    text = project.read_section(section_id)
    if not text.strip():
        raise WritingError(tr("section_empty"))
    keys = [k for k in keys if k in {r["id"] for r in project.references()}]
    if not keys:
        raise WritingError(tr("pick_reference"))
    try:
        discovery.complete_references(project, keys, fulltext=True, log=on_log)
    except Exception as exc:  # noqa: BLE001 - offline or a source down: go on with what there is
        if on_log:
            on_log(tr("complete_failed", error=exc))
    refs = {r["id"]: r for r in project.references() if r["id"] in keys}
    read = {k: b for k, r in refs.items() if (b := evidence.basis(project, r, text))}
    no_basis = [k for k in keys if k not in read]
    if not read:
        raise WritingError(tr("sources_no_basis"))
    block = "\n".join(f"- {k}: {references.label(refs[k])}\n  {b}" for k, b in read.items())
    prompt = prompts.render("suggest_sources", out_lang=prompts.out_lang(project.lang), references=block,
                            section_text=text)
    data = _run(project, provider, "suggest_sources", section_id, prompt, SOURCES_SCHEMA, on_log)
    items, dropped = [], 0
    for s in _dicts(data.get("sugestoes")):
        key = str(s.get("chave") or "").strip(" @[]")
        sentence = evidence.sentence_of(s.get("frase"), text)
        passage = evidence.in_source(project, refs[key], s.get("trecho")) if key in read else None
        if not sentence or not passage:
            dropped += 1
        elif not any(i["sentence"] == sentence and i["key"] == key for i in items):
            relation = s.get("relacao") if s.get("relacao") in ("apoia", "contraria") else "contexto"
            items.append({"sentence": sentence, "key": key, "passage": passage, "relation": relation,
                          "why": cut_quotes(str(s.get("porque") or ""), text, passage["text"])})
    items.sort(key=lambda i: text.find(i["sentence"]))
    return _save_board(project, section_id, "fontes", provider, items=items, dropped=dropped, no_basis=no_basis)


def cite(project: Project, section_id: str, sentence: str, key: str) -> None:
    """The author chose to cite a source in a sentence: add [@key] to it."""
    with project.lock:
        text = project.read_section(section_id)
        if key not in {r["id"] for r in project.references()}:
            raise WritingError(tr("pick_reference"))
        if text.count(sentence) != 1:
            raise WritingError(tr("sentence_changed"))
        cited = references.with_citation(sentence, key)
        project.write_section(section_id, text.replace(sentence, cited, 1), f"citou {key}")
        data = board(project, section_id, "fontes")
        for item in (data or {}).get("items", []):
            if item["sentence"] == sentence:
                item["sentence"] = cited
        if data:
            write_json(_board_file(project, section_id, "fontes"), data)


def compare_table(project: Project, section_id: str, provider: Provider, keys: list[str], on_log=None) -> dict:
    """The author's results beside those of the selected works, passage by passage. No text is proposed; both
    passages of a row must exist where the model says they are."""
    _require_llm(provider)
    sec = project.section(section_id)
    text = project.read_section(section_id)
    if not text.strip():
        raise WritingError(tr("section_empty"))
    excerpts = fulltext_excerpts(project, keys, text)
    if not excerpts:
        raise WritingError(tr("compare_no_fulltext"))
    block = "\n\n".join(f"### {k}\n{v}" for k, v in excerpts.items())
    prompt = prompts.render("compare_table", out_lang=prompts.out_lang(project.lang), section_title=sec.title,
                            section_text=text, excerpts=block)
    data = _run(project, provider, "compare_table", section_id, prompt, TABLE_SCHEMA, on_log)
    refs = {r["id"]: r for r in project.references()}
    rows, dropped = [], 0
    for r in _dicts(data.get("linhas")):
        key = str(r.get("chave") or "").strip(" @[]")
        mine = evidence.locate(r.get("meu_trecho"), text, min_chars=8, min_words=2)
        passage = evidence.in_source(project, refs[key], r.get("trecho_fonte")) if key in excerpts else None
        if not mine or not passage:
            dropped += 1
            continue
        rows.append({"subject": str(r.get("assunto") or ""), "mine": " ".join(mine.split()), "key": key,
                     "passage": passage, "question": cut_quotes(str(r.get("pergunta") or ""), text, passage["text"])})
    return _save_board(project, section_id, "comparacao", provider, rows=rows, dropped=dropped)


def _dicts(value) -> list[dict]:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def mark_numbers(text: str) -> str:
    """HTML of a passage with its numbers in bold."""
    out, last = [], 0
    for m in grounding.NUMBER.finditer(text):
        out += [html.escape(text[last: m.start()]), f"<strong>{html.escape(m.group(0))}</strong>"]
        last = m.end()
    return "".join(out) + html.escape(text[last:])


def fulltext_excerpts(project: Project, keys: list[str], section_text: str, per_work: int = 2500) -> dict[str, str]:
    """For each reference with a downloaded full text (OKF), the paragraphs most related to the section."""
    from .discovery import read_fulltext

    words = {w for w in re.findall(r"[^\W\d_]{5,}", section_text.lower())}
    refs = {r["id"]: r for r in project.references()}
    out = {}
    for k in keys:
        full = read_fulltext(project, refs.get(k) or {})
        if not full:
            continue
        paras = [p.strip() for p in re.split(r"\n\s*\n", full) if len(p.strip()) > 80]
        if semantic.enabled() and paras:
            # passages closest in meaning to the author's section (any language), numbers favoured
            sims = semantic.similarities(section_text[:4000], paras)
            rank = {id(p): s + (0.05 if re.search(r"\d", p) else 0) for p, s in zip(paras, sims, strict=True)}
            scored = sorted(paras, key=lambda p: -rank[id(p)])
        else:
            scored = sorted(paras, key=lambda p: (-len(words & set(re.findall(r"[^\W\d_]{5,}", p.lower())))
                                                  - (2 if re.search(r"\d", p) else 0)))
        chunk, size = [], 0
        for p in scored:
            if size + len(p) > per_work:
                break
            chunk.append(p)
            size += len(p)
        out[k] = "\n\n".join(chunk)
    return out


def compare_results(project: Project, section_id: str, provider: Provider, keys: list[str], on_log=None) -> Proposal:
    _require_llm(provider)
    sec = project.section(section_id)
    text = project.read_section(section_id)
    excerpts = fulltext_excerpts(project, keys, text)
    if not excerpts:
        raise WritingError("nenhuma das referências selecionadas tem texto completo baixado; use 'Baixar texto "
                           "completo' na aba Referências")
    block = "\n\n".join(f"### [@{k}]\n{v}" for k, v in excerpts.items())
    prompt = prompts.render("compare_results", out_lang=prompts.out_lang(project.lang), section_title=sec.title,
                            section_text=text, excerpts=block)
    data = _run(project, provider, "compare_results", section_id, prompt, COMPARE_SCHEMA, on_log)
    para = str(data.get("paragrafo") or "").strip()
    if not para:
        raise WritingError(str(data.get("notas") or "a IA não encontrou base para comparação nos trechos"))
    proposed, warnings = _ground(project, text, text.rstrip() + "\n\n" + para)
    full = {k: v for k, v in excerpts.items()}
    for f in grounding.check_numbers_against_fulltext(para, full):
        warnings.append(f["descricao"])
    return Proposal("compare", section_id, text, proposed, str(data.get("notas") or ""), warnings,
                    provider=provider.name, model=provider.model)


def interactive_edit(project: Project, section_id: str, provider: Provider, instruction: str,
                     selection: str = "", on_log=None) -> Proposal:
    _require_llm(provider)
    if not instruction.strip():
        raise WritingError("escreva o que deseja mudar")
    text = project.read_section(section_id)
    sel = f"Trecho selecionado pelo autor (foque nele): <<<{selection}>>>" if selection.strip() else ""
    prompt = prompts.render("interactive_edit", out_lang=prompts.out_lang(project.lang), instruction=instruction,
                            selection_block=sel, section_text=text)
    data = _run(project, provider, "interactive_edit", section_id, prompt, EDIT_SCHEMA, on_log)
    proposed, valid, dropped = text, [], 0
    for e in data.get("edits") or []:
        edit = clean_edit(e, proposed)
        if not edit:
            dropped += 1
            continue
        proposed = proposed.replace(edit["find"], edit["replace"], 1)
        valid.append({**edit, "justificativa": e.get("justificativa", "")})
    proposed, warnings = _ground(project, text, proposed)
    if dropped:
        warnings.append(f"{dropped} edição(ões) descartada(s): o trecho não aparecia exatamente uma vez no texto.")
    if not valid:
        notes = str(data.get("notas") or "").strip()
        raise WritingError(f"A IA não propôs mudanças. Motivo dela: {notes}" if notes
                           else "A IA não propôs nenhuma mudança aplicável.")
    return Proposal("edit", section_id, text, proposed, str(data.get("notas") or ""), warnings, valid,
                    provider=provider.name, model=provider.model)


def fix_finding(project: Project, section_id: str, provider: Provider, finding: dict, number: int,
                on_log=None) -> Proposal:
    """'I agree, fix it for me': the AI rewrites the flagged passage to address a review finding that came
    without a ready replacement. Same anchored edit + diff as an interactive edit; the author still accepts."""
    instruction = (f"Corrija o problema apontado pela revisão ({finding.get('rotulo', '')}): "
                   f"{finding.get('descricao', '')}")
    if finding.get("acao_sugerida"):
        instruction += f" Ação sugerida pelo revisor: {finding['acao_sugerida']}"
    instruction += (" Mude só o necessário, no trecho selecionado ou logo ao redor dele; preserve as citações "
                    "[@chave] e não invente dados, números nem referências.")
    prop = interactive_edit(project, section_id, provider, instruction, finding.get("excerpt", ""), on_log=on_log)
    prop.kind = "review_fix"
    prop.review = {"number": number, "group": finding["id"]}
    return prop


def diff_html(before: str, after: str) -> str:
    """Word-level inline diff (<del>/<ins>) for the proposal preview."""
    a, b = re.findall(r"\S+|\s+", before), re.findall(r"\S+|\s+", after)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(html.escape("".join(a[i1:i2])))
        if op in ("delete", "replace"):
            out.append(f"<del>{html.escape(''.join(a[i1:i2]))}</del>")
        if op in ("insert", "replace"):
            out.append(f"<ins>{html.escape(''.join(b[j1:j2]))}</ins>")
    return "".join(out).replace("\n", "<br>")
