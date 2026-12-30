"""Each citation is checked against its source, and what each reviewer concluded is on the page."""

import pytest
from fastapi.testclient import TestClient

from caneta import config, grounding
from caneta import project as store
from caneta.app import create_app
from caneta.llm.base import NullProvider
from caneta.review import citations, rounds

ABSTRACT = "A sobrevivência foi de 71%, contra 58% nas não irrigadas. O viveiro ficava em Belém."
TEXT = ("A irrigação reduz pela metade a mortalidade das mudas [@silva2021]. O viveiro ficava em Belém [@silva2021]. "
        "A espécie é nativa [@silva2021]. O solo era arenoso [@silva2021]. O manual recomenda sombra [@manual]. "
        "O plantio foi em março [@silva2021].\n")
HALF = "A irrigação reduz pela metade a mortalidade das mudas [@silva2021]."


@pytest.fixture
def project():
    proj = store.create("Mudas")
    proj.save_references([{"id": "silva2021", "title": "Irrigação", "abstract": ABSTRACT},
                          {"id": "manual", "title": "Manual de mudas"}])
    proj.write_section(proj.sections[1].id, TEXT, "autor")
    return proj


def answer(sentence, verdict, passage="", question="", key="silva2021"):
    return {"frase": sentence, "chave": key, "veredito": verdict, "trecho_fonte": passage, "pergunta": question}


def references_reviewer(fake, *citations, verdict="revisar"):
    return fake(replies={"Referências: fundamentação": {"parecer": verdict, "findings": [], "citacoes": list(citations)}})


def page(proj):
    return TestClient(create_app()).get(f"/p/{proj.slug}/s/{proj.sections[1].id}").text


def test_every_citation_gets_a_state_and_only_real_passages_are_shown(project, fake):
    provider = references_reviewer(
        fake,
        answer(HALF, "sustenta em parte", "a sobrevivência foi de 71%, contra 58% nas não irrigadas",
               "De onde vem “pela metade”?"),
        answer("O viveiro ficava em Belém", "sustenta", "O viveiro ficava em Belém"),
        answer("A espécie é nativa", "sustenta", "a espécie estudada é nativa da região amazônica"),
        answer("O solo era arenoso", "a base não fala disso"),
        answer("O manual recomenda sombra", "sustenta", "recomenda-se sombra de cinquenta por cento", key="manual"))
    sid = project.sections[1].id
    data = rounds.run_round(project, sid, provider)
    assert [c["state"] for c in data["citations"]] == [
        "partly", "supports", "unproven", "absent", "no_basis", "unchecked"]
    half = next(g for g in data["groups"] if g["excerpt"] == HALF)
    assert half["members"][0]["source"]["text"] == ABSTRACT[:56]
    assert half["members"][0]["pergunta"] == "De onde vem “pela metade”?"
    html = page(project)
    assert "O que a fonte diz:" in html and "71%, contra 58%" in html
    assert "1 de 6 sustentadas" in html
    assert "nativa da região amazônica" not in html and "cinquenta por cento" not in html  # words no source has


def test_contradiction_comes_before_partial_support(project, fake):
    provider = references_reviewer(fake, answer(HALF, "não sustenta", "contra 58% nas não irrigadas. O viveiro"),
                                   answer("O solo era arenoso", "a base não fala disso"))
    data = rounds.run_round(project, project.sections[1].id, provider)
    assert [g["prioridade"] for g in data["groups"] if "referencias" in g["roles"]] == ["alta", "média"]


def test_references_reviewer_reads_abstract_and_full_text(project, fake):
    (project.path / "okf").mkdir(exist_ok=True)
    (project.path / "okf" / "s.md").write_text(
        "# Full text\n\nO plantio das mudas irrigadas aconteceu em março, no início das chuvas, segundo o diário de campo.\n",
        encoding="utf-8")
    refs = project.references()
    refs[0]["caneta"] = {"okf_path": "okf/s.md"}
    project.save_references(refs)
    provider = references_reviewer(fake, answer("O plantio foi em março", "sustenta",
                                                "o plantio das mudas irrigadas aconteceu em março"))
    data = rounds.run_round(project, project.sections[1].id, provider)
    prompt = next(p for p in provider.prompts if "Referências: fundamentação" in p)
    assert "Resumo: A sobrevivência" in prompt and "Trechos do texto completo: O plantio" in prompt
    assert data["citations"][-1]["passage"]["kind"] == "fulltext"


def test_numbers_are_checked_in_the_full_text_without_ai(project):
    (project.path / "okf").mkdir(exist_ok=True)
    (project.path / "okf" / "s.md").write_text("# Full text\n\nA altura média foi de 45.3 cm em 1300 mudas.\n",
                                               encoding="utf-8")
    refs = project.references()
    refs[0]["caneta"] = {"okf_path": "okf/s.md"}
    project.save_references(refs)
    sid = project.sections[1].id
    project.write_section(sid, "A altura foi de 45,3 cm [@silva2021]. Foram 300 mudas [@silva2021].\n", "autor")
    found = [g["descricao"] for g in rounds.run_round(project, sid, NullProvider())["groups"]]
    assert len(found) == 1 and "300" in found[0]


def test_page_shows_what_each_reviewer_concluded(project, fake):
    provider = fake(replies={"Referências: fundamentação": {"parecer": "aprovar", "findings": []}},
                    default={"parecer": "revisar", "findings": [
                        {"excerpt": "isto não está na seção", "rotulo": "Erro", "prioridade": "alta", "descricao": "x"}]})
    rounds.run_round(project, project.sections[1].id, provider)
    html = page(project)
    assert "<strong>Editor:</strong>" in html and "pede revisão" in html and "1 descartado(s)" in html
    assert "aprova a seção" in html
    assert "parece pronta" not in html and "não quer dizer que a seção está pronta" in html


def test_ready_only_when_every_reviewer_approves(project, fake):
    rounds.run_round(project, project.sections[1].id, fake())
    assert "parece pronta" in page(project)


def test_without_ai_the_page_does_not_say_the_section_is_ready(project):
    cfg = config.load()
    assert cfg.provider == "none"
    rounds.run_round(project, project.sections[1].id, NullProvider())
    html = page(project)
    assert "parece pronta" not in html and "Sem IA, isso só diz" in html


@pytest.mark.parametrize("verdict, state", [("Sustenta.", "supports"), ("sim", "supports"), ("parcialmente", "partly"),
                                            ("Não", "contradicts"), ("não fala disso", "absent"), ("talvez", "unchecked")])
def test_verdict_in_other_words(verdict, state):
    assert citations._state(verdict) == state


def test_each_reason_keeps_its_own_question(project, fake):
    """The editor and the references reviewer flag the same sentence for different reasons."""
    provider = fake(
        replies={"Referências: fundamentação": {"parecer": "revisar", "citacoes": [
            answer(HALF, "em parte", "71%, contra 58% nas não irrigadas", "De onde vem a metade?")]}},
        default={"parecer": "revisar", "findings": [
            {"excerpt": HALF, "rotulo": "Clareza", "prioridade": "baixa", "descricao": "Falta o período.",
             "pergunta": "Em quantos meses?"}]})
    rounds.run_round(project, project.sections[1].id, provider)
    html = page(project)
    assert "2 revisores no mesmo trecho" in html
    assert html.index("sustenta só parte") < html.index("De onde vem a metade?") < html.index("Falta o período.") \
        < html.index("Em quantos meses?")


@pytest.mark.parametrize("lang, words", [("es", ["Cita escrita como texto", "no está en las referencias", "no encontrado(s)"]),
                                         ("en", ["Citation typed as text", "is not in the project's references", "not found"])])
def test_what_the_program_finds_is_in_the_language_of_the_screen(lang, words):
    cfg = config.load()
    cfg.lang = lang
    config.save(cfg)
    found = grounding.check_section("Segundo Souza et al. (2019), a taxa foi de 45,3% [@nada2020].", "intro", set(), "")
    found += grounding.check_numbers_against_fulltext("A taxa foi de 45,3% [@a].", {"a": "Nada aqui."})
    said = " ".join(f["descricao"] + " " + f["acao_sugerida"] for f in found)
    assert all(w in said for w in words), said
    assert not any(w in said for w in ("Citação", "não ", "Confira")), said
