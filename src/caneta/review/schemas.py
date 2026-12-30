"""Review vocabulary (from the review report format of the open book) and the finding schema."""

from __future__ import annotations

import re

from ..sections import METHOD_REVIEW_KINDS

ROLES: dict[str, dict] = {
    "editor": {"label": "Editor — clareza e estrutura", "default": True, "kinds": None},
    "metodologo": {"label": "Metodólogo — rigor", "default": True, "kinds": METHOD_REVIEW_KINDS},
    "referencias": {"label": "Referências — fundamentação", "default": True, "kinds": None},
    "adversario": {"label": "Adversário — objeções fortes", "default": False, "kinds": None},
    "leitor": {"label": "Leitor — frase a frase", "default": False, "kinds": None, "max_findings": 20},
}
LABELS = ("Erro", "Inconsistência", "Exagero", "Imprecisão", "Evidência insuficiente", "Clareza", "Estrutura")
PRIORITIES = ("crítica", "alta", "média", "baixa")
RANK = {"crítica": 3, "alta": 2, "média": 1, "baixa": 0}
OPEN, ACCEPTED, EDITED, REJECTED, DEFERRED = "aberto", "aceito", "editado", "rejeitado", "adiado"
RESOLVED = "resolvido"  # the author fixed it directly in the editor
GROUP_STATES = (OPEN, ACCEPTED, EDITED, REJECTED, DEFERRED, RESOLVED)
MAX_FINDINGS = 8

FINDING_SCHEMA = {
    "parecer": "aprovar | revisar",
    "findings": [
        {
            "excerpt": "trecho copiado LITERALMENTE da seção (mínimo 8 caracteres, sem reticências)",
            "rotulo": " | ".join(LABELS),
            "prioridade": " | ".join(PRIORITIES),
            "descricao": "qual é o problema, em uma ou duas frases",
            "pergunta": "uma pergunta ao autor, cuja resposta resolve o problema",
            "confianca": "alta | média | baixa",
        }
    ],
}
# assisted mode only: the reviewer may also propose the corrected text
ASSISTED_FIELDS = {
    "acao_sugerida": "o que o autor deve fazer",
    "edit": {"find": "trecho exato a substituir (ou null se a correção não for local)", "replace": "texto novo"},
}


def finding_schema(assisted: bool = False) -> dict:
    if not assisted:
        return FINDING_SCHEMA
    return {**FINDING_SCHEMA, "findings": [{**FINDING_SCHEMA["findings"][0], **ASSISTED_FIELDS}]}


def norm(text) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def roles_for(kind: str, include_adversary: bool = False, include_reader: bool = False) -> list[str]:
    asked = {"adversario": include_adversary, "leitor": include_reader}
    out = []
    for role, spec in ROLES.items():
        if not asked.get(role, True):
            continue
        if spec["kinds"] is None or kind in spec["kinds"]:
            out.append(role)
    return out
