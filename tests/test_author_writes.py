"""The author writes: by default the AI points out and asks; rewriting exists only in assisted mode."""

import re

import pytest
from fastapi.testclient import TestClient

from caneta import config
from caneta import project as store
from caneta.app import create_app
from caneta.llm import registry
from caneta.review import rounds

INTRO = "A irrigação reduz pela metade a mortalidade das mudas [@silva2023hidroides]. O manejo ainda é caro.\n"


@pytest.fixture
def client():
    c = TestClient(create_app(token="tok"))
    c.get("/auth", params={"t": "tok"}, follow_redirects=False)
    return c


@pytest.fixture
def intro(sample_refs):
    proj = store.create("Mudas")
    proj.save_references(sample_refs)
    sec = proj.sections[1]
    proj.write_section(sec.id, INTRO, "autor")
    return proj, sec.id


def with_ai(monkeypatch, provider):
    cfg = config.load()
    cfg.provider = "ollama"
    config.save(cfg)
    monkeypatch.setattr(registry, "build", lambda *a, **k: provider)
    return provider


REWRITERS = {"polish": {"extra": ""}, "edit": {"instruction": "deixe direto"}, "enrich": {"keys": ["silva2023hidroides"]},
             "compare": {"keys": ["silva2023hidroides"]}}


def test_rewriting_is_off_by_default_even_when_posted_directly(client, intro, fake, monkeypatch):
    proj, sid = intro
    provider = with_ai(monkeypatch, fake(default={"texto": "Texto da IA."}))
    base = f"/p/{proj.slug}/s/{sid}"
    page = client.get(base).text
    for path, data in REWRITERS.items():
        assert f'"{base}/{path}"' not in page
        r = client.post(f"{base}/{path}", data=data)
        assert "modo assistido" in r.text and "/jobs/" not in r.text
    assert provider.prompts == [] and proj.read_section(sid) == INTRO


def test_assisted_mode_is_turned_on_in_settings(client, intro, fake, monkeypatch):
    proj, sid = intro
    with_ai(monkeypatch, fake())
    assert 'hx-post="/setup/assisted"' in client.get("/setup").text
    client.post("/setup/assisted", data={"on": "1"})
    assert config.load().assisted
    assert f'"/p/{proj.slug}/s/{sid}/polish"' in client.get(f"/p/{proj.slug}/s/{sid}").text
    client.post("/setup/assisted", data={})
    assert not config.load().assisted


FINDING = {"excerpt": "reduz pela metade a mortalidade", "rotulo": "Exagero", "prioridade": "alta",
           "descricao": "O número não aparece. Escreva “A irrigação reduz em 31% a mortalidade das mudas no viveiro”.",
           "pergunta": "De onde vem “pela metade”?", "acao_sugerida": "Troque por: reduz em 31%",
           "edit": {"find": "pela metade", "replace": "em 31%"}}


def test_reviewers_ask_and_never_hand_over_the_text(client, intro, fake, monkeypatch):
    proj, sid = intro
    provider = with_ai(monkeypatch, fake(default={"parecer": "revisar", "findings": [FINDING]}))
    data = rounds.run_round(proj, sid, provider)
    group = data["groups"][0]
    assert group["perguntas"] == ["De onde vem “pela metade”?"]
    assert group["edit"] is None and not group["acao_sugerida"]
    assert "em 31%" not in group["descricao"] and "[…]" in group["descricao"]  # a suggested sentence is cut
    assert '"edit"' not in provider.prompts[0] and "Quem escreve é o autor" in provider.prompts[0]
    page = client.get(f"/p/{proj.slug}/s/{sid}").text
    assert "De onde vem “pela metade”?" in page and "31%" not in page
    assert "Responder no texto" in page and "Aceitar correção" not in page


def test_assisted_review_may_still_offer_a_correction(client, intro, fake, assisted, monkeypatch):
    proj, sid = intro
    provider = with_ai(monkeypatch, fake(default={"parecer": "revisar", "findings": [FINDING]}))
    rounds.run_round(proj, sid, provider)
    assert '"edit"' in provider.prompts[0]
    assert "Aceitar correção" in client.get(f"/p/{proj.slug}/s/{sid}").text
    # turned off afterwards: the correction written by the AI is no longer offered nor applied
    client.post("/setup/assisted", data={})
    page = client.get(f"/p/{proj.slug}/s/{sid}").text
    assert "Aceitar correção" not in page
    gid = re.search(r'id="g-(G1-\d+)"', page).group(1)
    client.post(f"/p/{proj.slug}/s/{sid}/decide", data={"number": 1, "group": gid, "action": "accept"})
    assert proj.read_section(sid) == INTRO


def test_spelling_corrections_do_not_need_assisted_mode(intro):
    group = {"roles": ["gramatica"], "edit": {"find": "a", "replace": "b"}}
    assert rounds.offered_edit(group) == group["edit"]
    assert rounds.offered_edit({**group, "roles": ["editor"]}) is None
