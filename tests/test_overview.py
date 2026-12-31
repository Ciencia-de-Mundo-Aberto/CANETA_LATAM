"""The first page, the example and the overview of the whole article."""

import re
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from caneta import config, example, i18n, manuscript_import, overview
from caneta import project as store
from caneta.app import create_app
from caneta.review import rounds


@pytest.fixture
def client():
    c = TestClient(create_app(token="tok"))
    c.get("/auth", params={"t": "tok"}, follow_redirects=False)
    return c


def use(lang: str) -> None:
    cfg = config.load()
    cfg.lang = lang
    config.save(cfg)


@pytest.mark.parametrize("lang", config.LANGS)
def test_the_example_shows_a_bit_of_everything(lang):
    use(lang)
    example.points.cache_clear()
    found = example.points(lang)
    assert {p["subject"] for p in found} == {"numbers", "citations", "claims", "text"}
    said = " ".join(s for p in found for s in p["says"])
    for clue in ("412", "Tavares (2022)", "(15)", "PMAE"):
        assert clue in said
    assert len({p["subject"] for p in found[:3]}) == 3 and all(p["urgent"] for p in found[:3])
    example.points.cache_clear()


def test_first_page_and_example(client):
    page = client.get("/").text
    assert "Conferir o meu artigo" in page and "Tavares (2022)" in page and "O texto fica neste computador" in page
    url = client.post("/projects/example").headers["HX-Redirect"]
    assert "exemplo inventado" in client.get(url).text
    assert client.post("/projects/example").headers["HX-Redirect"] == url  # the same one, not another copy
    assert url.split("/")[2] not in client.get("/").text  # it is not one of the author's manuscripts


def test_first_page_does_not_promise_more_than_it_does(client):
    cfg = config.load()
    cfg.languagetool = "public"
    config.save(cfg)
    page = client.get("/").text
    assert "O texto fica neste computador" not in page and "sai daqui" in page


def test_import_opens_the_overview_with_every_section_checked(client, tmp_path):
    source = example.source("pt_BR")
    r = client.post("/projects/import", files={"file": ("meu artigo.md", source.read_bytes())})
    url = r.headers["HX-Redirect"]
    assert url.endswith("/overview")
    slug = url.split("/")[2]
    proj = store.load(slug)
    assert proj.lang == "pt_BR"
    page = client.get(url).text
    assert "Pontos para você olhar: 12," in page and "Com prioridade alta: 5." in page
    assert client.get(f"/p/{slug}", follow_redirects=False).headers["location"] == url
    assert "/s/" in client.get(f"/p/{slug}/sections", follow_redirects=False).headers["location"]
    # the overview says what the review of each section says
    found, _ = overview.points(proj)
    reviewed = [(s.id, g["descricao"]) for s in proj.sections
                for g in rounds.run_round(proj, s.id, rounds.NullProvider())["groups"]
                if "digitadas como texto" not in g["descricao"]]  # usual in Word: Prepare says it once
    assert sorted((p["section"], p["descricao"]) for p in found) == sorted(reviewed)


def test_what_is_corrected_leaves_and_what_does_not_apply_stays_out(client):
    slug = client.post("/projects/example").headers["HX-Redirect"].split("/")[2]
    proj = store.load(slug)
    before, _ = overview.points(proj)
    results = next(s for s in proj.sections if s.kind == "results")
    proj.write_section(results.id, proj.read_section(results.id).replace("que que", "que"), "edicao do autor")
    after, aside = overview.points(proj)
    assert len(after) == len(before) - 1 and not aside

    refused = next(p for p in after if "PMAE" in p["descricao"])
    client.post(f"/p/{slug}/overview/aside", data={"mark": refused["mark"]})
    now, aside = overview.points(store.load(slug))
    assert [p["mark"] for p in aside] == [refused["mark"]] and refused["mark"] not in {p["mark"] for p in now}
    data = rounds.run_round(store.load(slug), refused["section"], rounds.NullProvider())  # nor in the review
    assert next(g for g in data["groups"] if "PMAE" in g["descricao"])["state"] == "rejeitado"
    client.post(f"/p/{slug}/overview/aside", data={"mark": ""})
    assert not store.load(slug).data["set_aside"]


def test_each_point_links_to_its_passage(client):
    slug = client.post("/projects/example").headers["HX-Redirect"].split("/")[2]
    proj = store.load(slug)
    links = re.findall(rf'/p/{slug}/s/(\w+)#trecho=([^"]+)"', client.get(f"/p/{slug}/overview").text)
    assert len(links) >= 12
    for sid, passage in links:
        assert " ".join(unquote(passage).split()) in " ".join(proj.read_section(sid).split())


def test_an_article_from_scratch_still_opens_on_the_next_section(client):
    slug = client.post("/projects/new", data={"title": "Novo", "lang": "pt_BR", "structure": "imrad"}).headers["HX-Redirect"].split("/")[2]
    assert "/s/" in client.get(f"/p/{slug}", follow_redirects=False).headers["location"]
    assert "ainda está sem texto" in client.get(f"/p/{slug}/overview").text


def test_text_of_the_article_is_escaped(client, tmp_path):
    md = "# T\n\n## Introdução\n\nEstudos mostram que <img src=x onerror=alert(1)> cresce \"assim\" 'sempre' nas escolas.\n"
    url = client.post("/projects/import", files={"file": ("a.md", md.encode())}).headers["HX-Redirect"]
    page = client.get(url).text
    assert "<img src=x" not in page and "%3Cimg" in page


def test_language_of_the_article_and_of_the_browser(tmp_path):
    assert manuscript_import.import_article(example.source("es")).lang == "es"
    assert manuscript_import.import_article(example.source("en")).lang == "en"
    assert i18n.preferred("en-US,en;q=0.9,pt;q=0.8") == "en"
    assert i18n.preferred("fr-FR,fr;q=0.9") == "pt_BR" and i18n.preferred("") == "pt_BR"


def test_warnings_that_used_to_be_wrong(tmp_path):
    f = tmp_path / "a.md"
    twice = "Por fim, foram recuperados os artigos que estavam nas duas bases, e cada um deles contou uma vez só na soma final."
    f.write_text("# T\n\n## Resumo\n\n" + " ".join(f"**Parte {n}:** " + "palavra " * 20 + "fim." for n in "ABCDE") +
                 f"\n\n## Metodologia\n\nBuscamos nos campos TI=título e AK=palavras. {twice}\n\n{twice}\n\n"
                 "Os dados estão na Tabela 2 e na Tabela 3.\n", encoding="utf-8")
    proj = manuscript_import.import_article(f, lang="pt_BR")
    said = {p["descricao"]: p for p in overview.points(proj)[0]}
    assert not [d for d in said if "Frase de" in d]  # each part of a structured abstract starts a sentence
    assert not [d for d in said if "TI" in d]  # explained right there
    floats = next(p for d, p in said.items() if "Tabela 2" in d)
    assert "não trouxe nenhum" in floats["descricao"] and floats["prioridade"] == "média"
    sid = proj.sections[1].id
    data = rounds.run_round(proj, sid, rounds.NullProvider())
    repeated = next(g for g in data["groups"] if "repete" in g["descricao"])
    assert not rounds.mark_stale(proj.read_section(sid), [repeated])[0]["stale"]  # it is there, twice
