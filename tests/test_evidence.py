"""Passages quoted by a model are shown only when the program finds them where the model says they are."""

import re

import pytest

from caneta import evidence, references, writing
from caneta import project as store

ABSTRACT = ("Mudas de paricá foram acompanhadas por 12 meses. A sobrevivência foi de 71%, contra 58% nas não irrigadas. "
            "O custo não foi avaliado.")
FULL = ("# Full text\n\nEstudamos 1300 mudas em viveiro, com irrigação diária por gotejamento.\n\n"
        "A **sobre-\nvivência** das mudas irrigadas chegou a 71 % depois de doze meses de acompanhamento no campo.\n")
RESULTS = "No nosso viveiro, 64% das mudas irrigadas sobreviveram.\nO manejo durou 10 meses.\n"


@pytest.fixture
def project():
    proj = store.create("Mudas")
    (proj.path / "okf").mkdir(exist_ok=True)
    (proj.path / "okf" / "lima.md").write_text(FULL, encoding="utf-8")
    proj.save_references([
        {"id": "silva2021", "title": "Irrigação de mudas", "abstract": ABSTRACT, "author": [{"family": "Silva"}]},
        {"id": "lima2022", "title": "Viveiros", "caneta": {"okf_path": "okf/lima.md", "fulltext": "pdf-layout"}},
        {"id": "so_titulo", "title": "Manual de mudas"}])
    return proj


def section(proj, n, text):
    proj.write_section(proj.sections[n].id, text, "autor")
    return proj.sections[n].id


def test_locate_returns_the_words_of_the_text_not_the_model_copy():
    text = "A “sobre-\nvivência” foi de 71%,  contra 58% nas não irrigadas."
    assert evidence.locate("a sobrevivência foi de 71%, contra 58% nas não irrigadas", text) == \
        "A “sobre-\nvivência” foi de 71%,  contra 58% nas não irrigadas"
    assert evidence.locate("a sobrevivência foi de 81%, contra 58% nas não irrigadas", text) is None
    assert evidence.locate("300 mudas em viveiro com irrigação", "Estudamos 1300 mudas em viveiro com irrigação.") is None
    assert evidence.locate("de 71%", text) is None  # too short to prove anything


def test_sentence_of_gives_the_whole_sentence():
    text = "Souza et al. (2021) mostram o ganho em viveiro. A irrigação\nreduz a mortalidade das mudas. Fim."
    assert evidence.sentence_of("reduz a mortalidade", text) == "A irrigação\nreduz a mortalidade das mudas."
    assert evidence.sentence_of("mostram o ganho", text) == "Souza et al. (2021) mostram o ganho em viveiro."
    assert evidence.sentence_of("frase que não existe", text) is None


@pytest.mark.parametrize("sentence, cited", [
    ("A irrigação ajuda.", "A irrigação ajuda [@x]."),
    ("A irrigação ajuda [@a].", "A irrigação ajuda [@a; @x]."),
    ("Segundo [@a], a irrigação ajuda", "Segundo [@a], a irrigação ajuda [@x]"),
    ("Já citada [@x].", "Já citada [@x].")])
def test_with_citation(sentence, cited):
    assert references.with_citation(sentence, "x") == cited


def test_sources_shows_only_passages_that_exist_and_never_writes(project, fake):
    sid = section(project, 1, "A irrigação reduz pela metade a mortalidade. O manejo é caro.\n")
    before = project.read_section(sid)
    provider = fake(default={"sugestoes": [
        {"frase": "A irrigação reduz pela metade a mortalidade.", "chave": "@silva2021", "relacao": "contraria",
         "trecho": "a sobrevivência foi de 71%, contra 58% nas não irrigadas", "porque": "Não é metade."},
        {"frase": "O manejo é caro.", "chave": "silva2021", "relacao": "apoia",
         "trecho": "o custo do manejo dobrou no período avaliado", "porque": "inventado"},
        {"frase": "Frase que o autor não escreveu.", "chave": "silva2021", "relacao": "apoia",
         "trecho": "Mudas de paricá foram acompanhadas por 12 meses"}]})
    data = writing.suggest_sources(project, sid, provider, ["silva2021", "so_titulo"])
    assert [(i["key"], i["relation"], i["passage"]["kind"]) for i in data["items"]] == [("silva2021", "contraria", "abstract")]
    assert data["dropped"] == 2 and data["no_basis"] == ["so_titulo"]
    assert "Manual de mudas" not in provider.prompts[-1]  # nothing to read there, so nothing is asked about it
    assert project.read_section(sid) == before


def test_author_cites_from_the_sources_page(project, fake):
    from fastapi.testclient import TestClient

    from caneta.app import create_app

    sid = section(project, 1, "A irrigação reduz pela metade a mortalidade. O manejo é caro.\n")
    writing.suggest_sources(project, sid, fake(default={"sugestoes": [
        {"frase": "A irrigação reduz pela metade a mortalidade.", "chave": "silva2021", "relacao": "apoia",
         "trecho": "a sobrevivência foi de 71%, contra 58% nas não irrigadas"}]}), ["silva2021"])
    client = TestClient(create_app())
    base = f"/p/{project.slug}/s/{sid}"
    assert f'href="{base}/sources"' in client.get(base).text
    page = client.get(f"{base}/sources").text
    assert "71%, contra 58%" in page and "no resumo" in page and "Citar nesta frase" in page
    sentence = re.search(r'name="sentence" value="([^"]+)"', page).group(1)
    page = client.post(f"{base}/cite", data={"sentence": sentence, "key": "silva2021"}).text
    assert "Citada nesta frase" in page
    assert project.read_section(sid).startswith("A irrigação reduz pela metade a mortalidade [@silva2021]. O manejo")
    # the sentence is no longer there as it was: nothing is changed, and the page says so
    assert "mudou no texto" in client.post(f"{base}/cite", data={"sentence": sentence, "key": "lima2022"}).text


def test_comparison_board_puts_both_passages_side_by_side(project, fake):
    from fastapi.testclient import TestClient

    from caneta.app import create_app

    sid = section(project, 3, RESULTS)
    provider = fake(default={"linhas": [
        {"assunto": "Sobrevivência", "meu_trecho": "64% das mudas irrigadas sobreviveram", "chave": "lima2022",
         "trecho_fonte": "a sobrevivência das mudas irrigadas chegou a 71 % depois de doze meses",
         "pergunta": "São 10 meses contra 12?"},
        {"assunto": "Inventado", "meu_trecho": "64% das mudas irrigadas sobreviveram", "chave": "lima2022",
         "trecho_fonte": "a sobrevivência das mudas irrigadas chegou a 91% depois de doze meses", "pergunta": "?"}]})
    data = writing.compare_table(project, sid, provider, ["lima2022"])
    assert len(data["rows"]) == 1 and data["dropped"] == 1
    assert project.read_section(sid) == RESULTS
    page = TestClient(create_app()).get(f"/p/{project.slug}/s/{sid}/comparison").text
    assert "<strong>64%</strong>" in page and "<strong>71 %</strong>" in page and "São 10 meses contra 12?" in page


def test_source_passages_are_escaped(project, fake):
    assert writing.mark_numbers("<b>12</b>") == "&lt;b&gt;<strong>12</strong>&lt;/b&gt;"
