"""The author writes: by default the AI points out and asks; rewriting exists only in assisted mode."""

import json
import re

import pytest
from fastapi.testclient import TestClient

from caneta import ai_text, config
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
    client.post("/setup/assisted", data={"on": "1", "confirmed": "1"})
    assert config.load().assisted
    assert f'"/p/{proj.slug}/s/{sid}/polish"' in client.get(f"/p/{proj.slug}/s/{sid}").text
    client.post("/setup/assisted", data={})
    assert not config.load().assisted


@pytest.mark.parametrize("lang, words", [
    ("pt_BR", ["frases escritas por ela", "ficam marcadas", "declaração de uso de IA", "revistas restringem"]),
    ("es", ["frases escritas por ella", "quedan marcadas", "declaración de uso de IA", "revistas restringen"]),
    ("en", ["sentences it wrote", "stay marked", "AI use declaration", "journals restrict"])])
def test_assisted_mode_warns_before_and_while_it_is_on(client, intro, lang, words):
    cfg = config.load()
    cfg.lang = lang
    config.save(cfg)
    proj, sid = intro
    pages = ["/", "/setup", f"/p/{proj.slug}/s/{sid}", f"/p/{proj.slug}/prepare", f"/p/{proj.slug}/export"]
    assert not any("assisted-on" in client.get(p).text for p in pages)

    asked = client.post("/setup/assisted", data={"on": "1"})
    assert not config.load().assisted  # asked only: the mode is still off
    warning = " ".join(re.sub(r"<[^>]+>", " ", asked.text).split())
    assert all(w in warning for w in words), warning
    button = re.search(r"<button[^>]*hx-vals='([^']+)'", asked.text).group(1)
    assert "<html" not in asked.text and json.loads(button) == {"on": "1", "confirmed": "1"}

    back = client.post("/setup/assisted", data=json.loads(button)).headers["HX-Redirect"]
    assert config.load().assisted and back.endswith("#assistido")
    for p in pages:  # the reminder is on every page, with the way to turn it off
        assert re.search(r'class="assisted-on".*?href="/setup#assistido"', client.get(p).text, re.S), p
    client.post("/setup/assisted", data={})
    assert not any("assisted-on" in client.get(p).text for p in pages)


FINDING = {"excerpt": "reduz pela metade a mortalidade", "rotulo": "Exagero", "prioridade": "alta",
           "descricao": "O número não aparece. Escreva “A irrigação reduz em 31% a mortalidade das mudas no viveiro”.",
           "pergunta": "De onde vem “pela metade”?", "acao_sugerida": "Troque por: reduz em 31%",
           "edit": {"find": "pela metade", "replace": "em 31%"}}


def test_reviewers_ask_and_never_hand_over_the_text(client, intro, fake, monkeypatch):
    proj, sid = intro
    provider = with_ai(monkeypatch, fake(default={"parecer": "revisar", "findings": [FINDING]}))
    data = rounds.run_round(proj, sid, provider)
    group = data["groups"][0]
    assert group["members"][0]["pergunta"] == "De onde vem “pela metade”?"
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


def test_reading_sentence_by_sentence_is_one_more_reviewer(client, intro, fake, monkeypatch):
    proj, sid = intro
    text = " ".join(f"A frase número {n:02d} fala de um valor alto." for n in range(30))
    proj.write_section(sid, text, "autor")
    reader = {"parecer": "revisar", "findings": [
        {"excerpt": f"número {n:02d} fala de um valor alto", "rotulo": "Clareza", "prioridade": "baixa",
         "descricao": "Alto quanto?", "pergunta": "Alto comparado a quê?"} for n in range(30)]}
    provider = with_ai(monkeypatch, fake(replies={"lê a seção frase a frase": reader}))
    assert 'name="reader"' in client.get(f"/p/{proj.slug}/s/{sid}").text
    monkeypatch.setattr(rounds, "make_groups", lambda findings, number: [
        {**f, "state": "aberto"} for f in findings])  # such similar sentences would be merged
    assert not rounds.run_round(proj, sid, provider)["groups"]
    found = rounds.run_round(proj, sid, provider, include_reader=True)["groups"]
    assert len(found) == 20 and {f["role"] for f in found} == {"leitor"}  # it reads more, so it may point out more
    assert "Não transforme os tópicos em texto" in provider.prompts[-1] + provider.prompts[-2] + provider.prompts[-3]


def test_text_accepted_from_the_ai_stays_marked_until_rewritten(client, intro, fake, assisted, monkeypatch):
    from test_app import wait_job

    proj, sid = intro
    with_ai(monkeypatch, fake(default={"texto": "A irrigação ajuda muito as mudas [@silva2023hidroides]. "
                                                "O manejo ainda é caro."}))
    base = f"/p/{proj.slug}/s/{sid}"
    nxt = wait_job(client, client.post(f"{base}/polish", data={"extra": ""}).text)
    client.post(f"{nxt}/accept", data={"text": "A irrigação ajuda muito as mudas [@silva2023hidroides]. O manejo ainda é caro."})
    written = "A irrigação ajuda muito as mudas [@silva2023hidroides]."
    assert ai_text.still_there(proj, sid, proj.read_section(sid)) == [written]  # the other one was the author's
    page = client.get(base).text
    assert 'id="ai-sentences"' in page and "1 frase(s) desta seção foram escritas pela IA" in page
    event = next(e for e in proj.events() if e["event"] == "ai_text_accepted")
    assert event["sentences"] == 1 and event["purpose"] == "polish" and "irrigação" not in str(event)
    client.post(f"{base}/save", data={"text": "Escrevi de novo. O manejo ainda é caro."})
    assert 'id="ai-sentences"' not in client.get(base).text


def test_correction_accepted_from_a_reviewer_is_marked_too(intro, fake, assisted, monkeypatch):
    proj, sid = intro
    provider = with_ai(monkeypatch, fake(default={"parecer": "revisar", "findings": [FINDING]}))
    data = rounds.run_round(proj, sid, provider)
    rounds.decide(proj, sid, 1, data["groups"][0]["id"], "accept")
    assert ai_text.still_there(proj, sid, proj.read_section(sid)) == [
        "A irrigação reduz em 31% a mortalidade das mudas [@silva2023hidroides]."]
