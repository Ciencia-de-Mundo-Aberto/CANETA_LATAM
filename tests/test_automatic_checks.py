"""The review without AI: what must not be reported, and what must not be left out in silence."""

import pytest

from caneta import grounding, prepare
from caneta import project as store
from caneta.llm.base import NullProvider
from caneta.review import rounds


@pytest.fixture
def project():
    return store.create("Artigo de teste", lang="pt_BR", mode="A", structure="empty")


def rules(text, kind="custom", **kw):
    return [f["rule"] for f in grounding.check_section(text, kind, set(), **kw)]


@pytest.mark.parametrize("text", ["A transparência de todo o ciclo de pesquisa.", "Todo el ciclo.", "No século XX."])
def test_ordinary_words_are_not_pending_marks(text):
    assert rules(text) == []


@pytest.mark.parametrize("text", ["TODO: rever.", "Conferir XXX.", r"\[inserir referência\] Isso mudou.", "[Completar dados]."])
def test_pending_marks_are_found(text):
    assert rules(text) == ["5"]


def test_keywords_line_is_not_a_cut_sentence():
    assert rules("O estudo terminou.\n\n**Palavras-chave:** solo; água; clima", "abstract") == []
    assert rules("O estudo terminou e\n\n**Palavras-chave:** solo; água", "abstract") == ["6"]


def test_percentages_of_the_results_need_no_source():
    text = "Do total, 48,07% dos artigos saíram em revistas comerciais."
    assert rules(text, "results") == []
    assert rules(text, "intro") == ["3"]
    assert rules("Estudos mostram que isso dobra as citações.", "results") == ["3"]


def test_a_long_list_says_how_many_stay_out():
    text = " ".join(f"Isso já foi visto (Autor{chr(97 + i)}, 2020)." for i in range(11))
    found = [f for f in grounding.check_section(text, "methods", set()) if f["rule"] == "11"]
    assert len(found) == 8 and "3" in found[-1]["descricao"].split(". ")[-1]
    assert found[0]["descricao"].count(". ") < found[-1]["descricao"].count(". ")


def test_the_imported_latex_does_not_support_itself(project):
    folder = project.path / "material" / "latex-source"
    folder.mkdir(parents=True)
    (folder / "main.tex").write_text("O preço subiu 300\\% na década.", encoding="utf-8")
    (project.path / "material" / "dados.csv").write_text("total;42", encoding="utf-8")
    text = rounds.material_text(project)
    assert "42" in text and "300" not in text


def test_a_rejected_finding_does_not_come_back(project):
    sec = project.add_section("Introdução", "intro", "Estudos mostram que isso dobra as citações.\n")
    first = rounds.run_round(project, sec.id, NullProvider())
    rounds.decide(project, sec.id, 1, first["groups"][0]["id"], "reject", reason="é a minha hipótese")
    for n in (2, 3):
        again = rounds.run_round(project, sec.id, NullProvider())
        assert again["round"] == n and [g["state"] for g in again["groups"]] == ["rejeitado"]
    project.write_section(sec.id, "Pesquisas mostram que isso triplica as citações.\n", "a")
    assert [g["state"] for g in rounds.run_round(project, sec.id, NullProvider())["groups"]] == ["aberto"]


def test_statement_section_comes_before_a_mention_and_typed_references_are_not_counted(project):
    project.add_section("Resultados", "results", "O financiamento público cresceu.\n")
    before = next(i for i in prepare.checklist(project) if i["id"] == "total")["detail"]
    project.add_section("Financiamento", "custom", "Bolsa da CAPES.\n")
    project.add_section("REFERÊNCIAS", "custom", "SOUZA, A. Um título. 2020.\n")
    items = {i["id"]: i for i in prepare.checklist(project)}
    assert "Financiamento" in items["funding"]["detail"]
    assert before.startswith("4 ") and items["total"]["detail"].startswith("7 ")


def test_a_country_and_a_year_are_not_a_citation():
    assert grounding.loose_citations("- França (2018). O consórcio saiu, diz Souza (2021).") == ["Souza (2021)"]
