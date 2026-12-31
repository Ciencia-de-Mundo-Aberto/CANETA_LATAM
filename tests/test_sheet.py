"""The sheet to print, and what it says about AI and about what left the computer."""

import html

import pytest
from fastapi.testclient import TestClient

from caneta import authors, config, example, journals, sheet, style
from caneta import project as store
from caneta.app import create_app
from caneta.llm.api_providers import OpenAICompat
from caneta.review import rounds


@pytest.fixture
def client():
    c = TestClient(create_app(token="tok"))
    c.get("/auth", params={"t": "tok"}, follow_redirects=False)
    return c


@pytest.fixture
def proj():
    return example.open_project("pt_BR")


def page_of(client, proj) -> str:
    return html.unescape(client.get(f"/p/{proj.slug}/sheet").text)


def test_the_sheet_has_every_open_point_and_is_not_a_seal(client, proj):
    page = page_of(client, proj)
    assert "não diz que o artigo está pronto nem que será aceito" in page
    assert "Pontos em aberto: 12" in page and "exemplo inventado" in page and "Vila Serena" in page
    for p in sheet.of(proj)["found"]:
        assert all(s in page for s in p["says"])
    assert "Nenhuma IA foi usada na CANETA" in page and "nada do artigo saiu do computador" in page
    assert f"/p/{proj.slug}/sheet" in client.get(f"/p/{proj.slug}/overview").text


def test_what_the_author_set_aside_is_shown_as_such(client, proj):
    mark = sheet.of(proj)["found"][0]["mark"]
    client.post(f"/p/{proj.slug}/overview/aside", data={"mark": mark})
    page = page_of(client, store.load(proj.slug))
    assert "Pontos em aberto: 11" in page and "Recusados por quem escreve" in page


@pytest.mark.parametrize("lang", config.LANGS)
def test_every_language(client, lang):
    cfg = config.load()
    cfg.lang = lang
    config.save(cfg)
    page = page_of(client, example.open_project(lang))
    assert "sheet_" not in page and "overview_" not in page


def test_grammar_sent_to_the_public_server_is_said_even_when_it_fails(client, proj, monkeypatch):
    cfg = config.load()
    cfg.languagetool = "public"
    config.save(cfg)

    def down(*a, **k):
        raise style.httpx.ConnectError("fora do ar")

    monkeypatch.setattr(style.httpx, "post", down)
    rounds.run_round(proj, proj.sections[0].id, rounds.NullProvider())
    said = " ".join(sheet.left(proj))
    assert "LanguageTool" in said and proj.sections[0].title in said
    assert "nada do artigo saiu" not in client.get(f"/p/{proj.slug}/log").text


@pytest.mark.parametrize(("url", "host"), [("http://localhost:8081/v2", ""), ("http://127.0.0.1:8081/v2", ""),
                                           ("https://lt.universidade.br/v2", "lt.universidade.br")])
def test_an_own_server_counts_when_it_is_another_machine(url, host):
    cfg = config.load()
    cfg.languagetool, cfg.languagetool_url = "local", url
    config.save(cfg)
    assert style.goes_to() == host


def test_ai_on_the_internet_and_on_this_computer(proj, fake):
    sid = proj.sections[0].id
    proj.log_ai("review", "ollama", "qwen", "texto", True, sid, url="http://localhost:11434/v1")
    assert "neste computador" in sheet.ai(proj)[0] and not sheet.left(proj)
    proj.log_ai("review", "ollama", "qwen", "texto", True, sid, url="http://10.0.0.5:11434/v1")
    assert "10.0.0.5" in " ".join(sheet.left(proj))
    proj.log_ai("review", "openai-api", "gpt", "texto", False, sid, url=OpenAICompat("openai-api", None, "k", "gpt").base_url)
    said = " ".join(sheet.left(proj))  # the call failed, but the text had already gone
    assert "OpenAI" in said and "3 vez(es)" in sheet.ai(proj)[0] and "Nenhum texto proposto" in sheet.ai(proj)[1]


def test_journals_and_orcid(client, proj, monkeypatch):
    monkeypatch.setattr(journals, "to_ask", lambda rows: ["a", "b"])
    monkeypatch.setattr(journals, "doaj_status", lambda rows: {})
    client.get(f"/p/{proj.slug}/journal/status?id=x")
    client.get(f"/p/{proj.slug}/journal/status?id=x")
    monkeypatch.setattr(authors, "from_orcid", lambda oid: {"name": "F", "affiliation": "", "email": "", "orcid": oid})
    client.post(f"/p/{proj.slug}/authors", data={"name": "", "affiliation": "", "email": "", "orcid": "0000-0002-1825-0097",
                                                "action": "orcid:0"})
    said = " ".join(sheet.left(proj))
    assert "ISSN de 2 revista(s)" in said and "ORCID" in said


def test_a_project_from_before_does_not_promise(client, proj):
    del proj.data["departures"]
    proj.save()
    page = page_of(client, proj)
    assert "nada do artigo saiu" not in page and "não anotava tudo" in page
