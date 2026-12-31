"""Word files whose headings are only bold or capital paragraphs: the sections are recognized by their names."""

import pytest

from caneta import manuscript_import, overview
from caneta import project as store

BODY = "Um parágrafo comum, com mais de uma frase. Ele não é título."


def sections(tmp_path, md: str) -> store.Project:
    f = tmp_path / "artigo.md"
    f.write_text(md, encoding="utf-8")
    return manuscript_import.import_article(f, lang="pt_BR")


@pytest.mark.parametrize("mark", ["**{}**", "{}"])
def test_bold_or_capitals(tmp_path, mark):
    heads = ["RESUMO", "1 INTRODUÇÃO", "2 MATERIAIS E MÉTODOS", "3 RESULTADOS E DISCUSSÃO", "REFERÊNCIAS"]
    md = "**Um título qualquer do artigo**\n\nFulana de Tal\n\n" + "\n\n".join(f"{mark.format(h)}\n\n{BODY}" for h in heads)
    proj = sections(tmp_path, md)
    assert proj.title == "Um título qualquer do artigo"
    assert [s.title for s in proj.sections] == ["Abertura", *heads]
    assert [s.kind for s in proj.sections[1:]] == ["abstract", "intro", "methods", "results", "custom"]
    assert proj.data["import_report"] == {"headings": 5}


def test_subheadings_captions_and_other_sections(tmp_path):
    md = "\n\n".join(["**RESUMO**", BODY, "**1. INTRODUÇÃO**", BODY, "**1.1 Objetivos**", BODY, "**ÁREA DE ESTUDO**", BODY,
                      "**Tabela 1 – Locais de coleta**", "**2. METODOLOGIA**", "**Coleta**", BODY, "**Atenção:** começa em negrito."])
    proj = sections(tmp_path, md)
    assert [s.title for s in proj.sections] == ["RESUMO", "1. INTRODUÇÃO", "2. METODOLOGIA"]
    intro, methods = proj.read_section(proj.sections[1].id), proj.read_section(proj.sections[2].id)
    assert "## 1.1 Objetivos" in intro and "## ÁREA DE ESTUDO" in intro and "**Tabela 1 – Locais" in intro
    assert "## Coleta" in methods and "**Atenção:** começa" in methods


def test_abstract_on_the_same_line(tmp_path):
    proj = sections(tmp_path, f"Título do artigo\n\n**Resumo:** {BODY}\n\nIntrodução\n\n{BODY}\n\nMetodologia\n\n{BODY}")
    assert [(s.title, s.kind) for s in proj.sections] == [("Resumo", "abstract"), ("Introdução", "intro"), ("Metodologia", "methods")]
    assert proj.read_section(proj.sections[0].id).strip() == BODY


def test_a_table_keeps_its_columns(tmp_path):
    table = "  ------- -------\n  Local   Número\n  Norte   12\n  ------- -------"
    proj = sections(tmp_path, f"INTRODUÇÃO\n\n{BODY}\n\nRESULTADOS\n\n{table}\n\n{BODY}")
    assert table in proj.read_section(proj.sections[1].id)


def test_when_the_names_are_not_there_it_says_so(tmp_path):
    proj = sections(tmp_path, f"**Um começo**\n\n{BODY}\n\n**Outra parte**\n\n{BODY}")
    assert len(proj.sections) == 1 and proj.data["import_report"] == {"no_headings": 1}
    assert "**Outra parte**" in proj.read_section(proj.sections[0].id)


def test_who_signs_is_not_the_abstract(tmp_path):
    proj = sections(tmp_path, f"Fulana de Tal, Universidade Inventada\n\n# Resumo\n\n{BODY}\n\n# Introdução\n\n{BODY}\n")
    assert [(s.title, s.kind) for s in proj.sections][:2] == [("Abertura", "custom"), ("Resumo", "abstract")]
    assert "import_report" not in proj.data
    assert not [p for p in overview.points(proj)[0] if p["section_title"] == "Abertura"]


def test_a_table_after_the_references_is_not_a_reference(tmp_path):
    table = "  ------- -------\n  Local   Número\n  Norte   12\n  ------- -------"
    ref = "Souza, A. (2021). Um estudo inventado sobre rios. Revista Inventada, 3(2), 1-9."
    proj = sections(tmp_path, f"# Introdução\n\nOutros já mediram isso (Souza, 2021).\n\n# Referências\n\n{ref}\n\n{table}\n")
    assert not [p for p in overview.points(proj)[0] if p["section_title"] == "Referências"]
