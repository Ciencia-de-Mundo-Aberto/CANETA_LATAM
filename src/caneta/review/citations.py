"""Does the source say what the sentence says? The references reviewer answers for each citation of a section,
quoting the source; the program looks for the quote in the source before showing it.

Every citation gets one state, so that nothing the reviewer skipped looks checked:
    supports · partly · contradicts   the reviewer's reading, with a passage found in the source
    absent                            the reviewer found nothing about it in what it read of the source
    unproven                          the reviewer gave a reading, but its quote is not in the source
    no_basis                          only the title is known: there was nothing to read
    unchecked                         the reviewer did not answer for this citation"""

from __future__ import annotations

import re

from .. import evidence, references
from ..i18n import tr
from ..project import Project
from ..sections import fold
from .anchoring import cut_quotes
from .schemas import norm

SCHEMA = [{"frase": "frase da seção que tem a citação, copiada LITERALMENTE", "chave": "chave citada nela",
           "veredito": "sustenta | sustenta em parte | não sustenta | a base não fala disso",
           "trecho_fonte": "trecho copiado LITERALMENTE da base dessa referência (vazio se ela não fala disso)",
           "pergunta": "pergunta ao autor quando a fonte não sustenta por completo; senão, vazio"}]
TO_REVIEW = {"contradicts": ("alta", "Exagero"), "partly": ("média", "Exagero"),
             "absent": ("média", "Evidência insuficiente")}


def _state(verdict) -> str:
    """Small models do not always repeat the options word for word."""
    v = fold(norm(verdict))
    if re.search(r"nao (fala|trata|menciona|aborda|consta)|ausente", v):
        return "absent"
    if re.search(r"parte|parcial", v):
        return "partly"
    if re.match(r"nao\b|contrad|contrar", v):
        return "contradicts"
    return "supports" if re.match(r"sustenta|apoia|sim\b|confirma", v) else "unchecked"


def check(project: Project, text: str, answers) -> list[dict]:
    """One entry per (sentence, citation) of the section: {"sentence", "key", "state", "passage", "question"}."""
    refs = {r["id"]: r for r in project.references()}
    given: dict[tuple[str, str], dict] = {}
    for a in answers if isinstance(answers, list) else []:
        if isinstance(a, dict):
            sentence = evidence.sentence_of(a.get("frase"), text)
            given.setdefault((sentence or "", str(a.get("chave") or "").strip(" @[]")), a)
    out = []
    for sentence in evidence.raw_sentences(text):
        for key in references.cited_keys(sentence):
            if key not in refs:  # already pointed out by the grounding rules
                continue
            answer, passage = given.get((sentence, key)), None
            if not evidence.source_texts(project, refs[key]):
                state = "no_basis"
            elif answer is None:
                state = "unchecked"
            else:
                state = _state(answer.get("veredito"))
                if state not in ("unchecked", "absent"):
                    passage = evidence.in_source(project, refs[key], answer.get("trecho_fonte"))
                    state = state if passage else "unproven"
            known = [text] + [t for _, t in evidence.source_texts(project, refs[key])]
            question = cut_quotes(norm((answer or {}).get("pergunta")), *known) if state in TO_REVIEW else ""
            out.append({"sentence": sentence, "key": key, "state": state, "passage": passage,
                        "question": question})
    return out


def findings(checked: list[dict]) -> list[dict]:
    """The citations the author should look at, as review findings that carry the source's passage."""
    out = []
    for c in checked:
        if c["state"] not in TO_REVIEW:
            continue
        priority, label = TO_REVIEW[c["state"]]
        out.append({"role": "referencias", "excerpt": c["sentence"], "rotulo": label, "prioridade": priority,
                    "descricao": tr(f"cite_{c['state']}", key=c["key"]), "pergunta": c["question"], "edit": None,
                    "confianca": "média", "source": {"key": c["key"], **c["passage"]} if c["passage"] else None})
    return out
