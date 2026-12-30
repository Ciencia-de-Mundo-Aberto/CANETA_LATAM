"""What is missing to submit, and the declaration of AI use written from the log."""

import pytest
from fastapi.testclient import TestClient

from caneta import grounding, prepare
from caneta import project as store
from caneta.app import create_app
from caneta.llm.base import NullProvider
from caneta.review import rounds

ABSTRACT = ("Avaliamos a irrigação de mudas de paricá em viveiro durante dez meses com quatro tratamentos.\n\n"
            "Palavras-chave: irrigação; mudas; viveiro\n")
ENGLISH = "We evaluated the irrigation of paricá seedlings in a nursery for ten months with four treatments.\n"
NORMS = ("O resumo terá até 10 palavras, em português e inglês, com 4 a 6 palavras-chave. Avaliação duplo-cega. "
         "Informar financiamento.")


@pytest.fixture
def project():
    proj = store.create("Irrigação de mudas")
    s = {x.kind: x.id for x in proj.sections}
    proj.write_section(s["abstract"], ABSTRACT, "autor")
    for kind in ("intro", "methods", "results", "discussion", "conclusion"):
        proj.write_section(s[kind], f"Texto da seção {kind} [@silva2021].\n", "autor")
    proj.save_references([{"id": "silva2021", "title": "Mudas", "author": [{"family": "Silva"}],
                           "issued": {"date-parts": [[2021]]}}])
    return proj


@pytest.fixture
def client():
    return TestClient(create_app())


def state(proj, name):
    return [i["state"] for i in prepare.checklist(proj) if i["id"] == name]


def detail(proj, name):
    return next(i["detail"] for i in prepare.checklist(proj) if i["id"] == name)


def test_without_guidelines_it_only_counts(project):
    assert state(project, "abstract") == ["info"] and "15 palavras" in detail(project, "abstract")
    assert state(project, "keywords") == ["info"] and state(project, "norms") == ["check"]
    assert state(project, "references") == ["ok"] and state(project, "empty") == []
    assert state(project, "journal") == ["todo"] and state(project, "authors") == ["todo"]
    assert state(project, "funding") == ["check"]  # nobody said it is required


def test_pasted_guidelines_are_read_corrected_and_compared(project, client):
    base = f"/p/{project.slug}/prepare"
    client.post(f"{base}/norms", data={"norms_text": NORMS, "action": "read"})
    proj = store.load(project.slug)
    assert prepare.get_norms(proj)["limits"] == {"abstract_words": 10, "keywords_min": 4, "keywords_max": 6}
    assert state(proj, "abstract") == ["todo"] and "Passou 5" in detail(proj, "abstract")
    assert state(proj, "keywords") == ["todo"] and "mínimo é 4" in detail(proj, "keywords")
    assert "inglês" in detail(proj, "languages") and state(proj, "funding") == ["todo"]
    assert state(proj, "anonymous") == ["todo"]
    page = client.get(base).text
    assert 'value="10"' in page and "O resumo terá até 10 palavras" in page  # where the number was read
    # the author corrects what was misread; the pasted text stays
    client.post(f"{base}/norms", data={"norms_text": NORMS, "action": "save", "abstract_words": "20",
                                       "keywords_min": "", "languages": ["pt"]})
    proj = store.load(project.slug)
    assert state(proj, "abstract") == ["ok"] and state(proj, "keywords") == ["info"]
    assert state(proj, "languages") == [] and state(proj, "anonymous") == [] and prepare.get_norms(proj)["text"] == NORMS


def test_the_word_limit_reaches_the_review_of_the_abstract(project):
    project.data["norms"] = {"limits": {"abstract_words": 10}}
    project.save()
    sid = project.sections[0].id
    found = [g["descricao"] for g in rounds.run_round(project, sid, NullProvider())["groups"]]
    assert any("15 palavras; o limite da revista é 10" in d for d in found)
    assert not [g for g in rounds.run_round(project, project.sections[1].id, NullProvider())["groups"]
                if "limite" in g["descricao"]]


def test_abstracts_in_two_languages_inside_one_section(project):
    project.write_section(project.sections[0].id, f"{ABSTRACT}\n## Abstract\n\n{ENGLISH}\n**Keywords:** seedlings, nursery\n",
                          "autor")
    got = [(a["lang"], a["words"], a["keywords"]) for a in prepare.abstracts(project)]
    assert got == [("pt", 15, ["irrigação", "mudas", "viveiro"]), ("en", 16, ["seedlings", "nursery"])]


def test_words_are_counted_as_a_word_processor_does():
    assert grounding.count_words("O guarda-chuva custa 45,30 reais [@silva2021; @lima2022].") == 5
    assert grounding.count_words("# Título\n\n![Figura](figures/a.png){#fig:a}\n\n**Duas** *palavras* $$x+y$$") == 3


def test_what_the_program_can_find(project):
    s = project.sections
    project.write_section(s[1].id, "Já se sabe (Souza et al., 2019) [@nada]. TODO: rever. ![Mapa](figures/mapa.png)\n", "a")
    project.write_section(s[2].id, "", "a")
    project.data["authors"] = [{"name": "Ana Souza Lima", "email": "ana@ufal.br", "corresponding": True}]
    project.data["blind"] = True
    project.save()
    project.write_section(s[5].id, "Agradecemos ao CNPq. Contato: ana@ufal.br.\n", "a")
    assert "nada" in detail(project, "unknown") and "Souza et al." in detail(project, "loose")
    assert "Introdução" in detail(project, "pending") and "figures/mapa.png" in detail(project, "figures")
    assert "Materiais e Métodos" in detail(project, "empty")
    assert state(project, "authors") == ["ok"] and "ana@ufal.br" in detail(project, "anonymous")
    assert state(project, "funding") == ["check"] and "Conclusões" in detail(project, "funding")


# ------------------------------------------------------------------ declaration
def ai(proj, purpose, section, ok=True, model="modelo-x", provider="nvidia-nim"):
    proj.log_ai(purpose, provider, model, "prompt", ok, section)


def test_declaration_comes_from_the_log(project):
    s = project.sections
    assert "não tem nenhum uso" in prepare.declaration(project)
    ai(project, "review", s[1].id)
    ai(project, "review", s[2].id)
    ai(project, "suggest_sources", s[1].id)
    ai(project, "polish", s[3].id, ok=False)  # never answered: nothing came out of it
    text = prepare.declaration(project)
    assert "modelo-x (NVIDIA NIM)" in text
    assert "Revisão crítica, com apontamentos e perguntas aos autores (Introdução e Materiais e Métodos)" in text
    assert "reescrita" not in text and "nenhum texto proposto" in text
    project.log("ai_text_accepted", section=s[3].id, purpose="polish", sentences=2)
    assert "aceito pelos autores nas seções: Resultados." in prepare.declaration(project)


def test_declaration_counts_every_call_and_old_projects(project):
    s = project.sections
    ai(project, "review", s[1].id, model="primeiro")
    for _ in range(300):
        project.log("section_state", section=s[1].id)
    project.log("section_written", section=s[4].id, reason="ia polish aceita")  # before sentences were counted
    text = prepare.declaration(project)
    assert "primeiro" in text and "nas seções: Discussão." in text


def test_declaration_is_in_the_language_of_the_manuscript():
    proj = store.create("Seedlings", lang="en")
    ai(proj, "review", proj.sections[1].id, provider="ollama", model="qwen")
    text = prepare.declaration(proj)
    assert text.startswith("Artificial intelligence was used") and "qwen (run on the authors' computer)" in text


def test_declaration_is_edited_and_goes_to_the_manuscript(project, client):
    ai(project, "review", project.sections[1].id)
    base = f"/p/{project.slug}/prepare"
    assert state(project, "ai") == ["todo"]
    page = client.get(base).text
    assert "Texto colado de fora conta como seu" in page and "modelo-x" in page
    client.post(f"{base}/declaration", data={"text": "Meu texto.", "action": "save"})
    assert "Meu texto." in client.get(base).text
    ai(project, "review", project.sections[1].id)
    assert "novos usos de IA depois" in client.get(base).text
    r = client.post(f"{base}/declaration", data={"text": "Meu texto revisto.", "action": "insert"})
    proj = store.load(project.slug)
    last = proj.sections[-1]
    assert last.title == "Declaração de uso de IA" and proj.read_section(last.id) == "Meu texto revisto.\n"
    assert r.headers["HX-Redirect"].endswith(last.id)
    assert state(proj, "ai") == ["check"]  # the abstract does not mention it
    client.post(f"{base}/declaration", data={"text": "Versão 2.", "action": "insert"})  # updates, never duplicates
    assert len(store.load(project.slug).sections) == len(proj.sections)
    client.post(f"{base}/declaration", data={"text": "x", "action": "rebuild"})
    assert "modelo-x" in client.get(base).text


@pytest.mark.parametrize("lang", ["pt_BR", "es", "en"])
def test_page_has_every_string_in_the_three_languages(project, client, lang):
    import re

    from caneta import config

    cfg = config.load()
    cfg.lang = lang
    config.save(cfg)
    ai(project, "review", project.sections[1].id)
    page = client.get(f"/p/{project.slug}/prepare").text
    assert not re.findall(r">\s*(?:prep|norm|norms|decl|unit|lang)_\w+", page)
