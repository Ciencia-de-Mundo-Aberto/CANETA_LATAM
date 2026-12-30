"""Accepting an AI proposal keeps what the author typed while the AI worked."""

import re
import time

import pytest
from fastapi.testclient import TestClient

from caneta import ai_text, app, config, merge
from caneta import project as store
from caneta.llm import registry

BASE = "Primeira frase. Segunda frase.\n\nTerceira frase.\n"
POLISHED = "Primeira frase, polida. Segunda frase.\n\nTerceira frase, polida.\n"


@pytest.mark.parametrize("mine, theirs, text, left_out", [
    (BASE, POLISHED, POLISHED, []),
    (BASE.replace("Segunda frase.", "Segunda frase minha."), BASE, BASE.replace("Segunda frase.", "Segunda frase minha."), []),
    # different sentences: both stay
    (BASE.replace("Segunda frase.", "Segunda frase minha."), POLISHED,
     POLISHED.replace("Segunda frase.", "Segunda frase minha."), []),
    # added at the end, and a paragraph in the middle
    (BASE + "Quarta frase.\n", POLISHED, POLISHED + "Quarta frase.\n", []),
    (BASE.replace("\n\n", "\n\nParágrafo novo.\n\n"), POLISHED, POLISHED.replace("\n\n", "\n\nParágrafo novo.\n\n"), []),
    # the same sentence: the author's stays and the AI's is shown
    (BASE.replace("Terceira frase.", "Terceira, minha."), POLISHED,
     POLISHED.replace("Terceira frase, polida.", "Terceira, minha."), ["Terceira frase, polida."]),
    # both made the same change
    (POLISHED, POLISHED, POLISHED, []),
    # the author erased everything meanwhile
    ("", POLISHED, "", ["Primeira frase, polida.", "Terceira frase, polida."]),
    ("Texto novo inteiro.", "", "Texto novo inteiro.", []),
])
def test_merge_keeps_the_author(mine, theirs, text, left_out):
    assert merge.merge(BASE, mine, theirs) == (text, left_out)


@pytest.fixture
def client(monkeypatch, fake):
    cfg = config.load()
    cfg.assisted = True
    config.save(cfg)
    provider = fake(default={"texto": POLISHED.strip(), "notas": ""})
    monkeypatch.setattr(registry, "build", lambda *a, **k: provider)
    c = TestClient(app.create_app(token="tok"))
    c.get("/auth", params={"t": "tok"})
    return c


@pytest.fixture
def proposal(client):
    """(project, section id, address of the proposal) of a section the AI has just polished."""
    proj = store.create("Artigo")
    sid = proj.sections[1].id
    proj.write_section(sid, BASE.strip(), "test")
    html = client.post(f"/p/{proj.slug}/s/{sid}/polish", data={"extra": ""}).text
    for _ in range(100):
        nxt = client.get(re.search(r'hx-get="(/jobs/\w+)"', html).group(1)).headers.get("HX-Redirect")
        if nxt:
            return proj, sid, nxt
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_text_typed_while_the_ai_worked_is_kept(client, proposal):
    proj, sid, url = proposal
    typed = BASE.strip().replace("Segunda frase.", "Segunda frase minha.").replace("Terceira frase.", "Terceira, minha.")
    client.post(f"/p/{proj.slug}/s/{sid}/save", data={"text": typed})
    page = client.get(url).text
    assert "O seu texto foi mantido" in page and "<li>Terceira frase, polida.</li>" in page
    client.post(f"{url}/accept", data={"text": re.search(r"<textarea[^>]*>(.*?)</textarea>", page, re.S).group(1),
                                       "rev": 1})
    assert store.load(proj.slug).read_section(sid) == typed.replace("Primeira frase.", "Primeira frase, polida.")
    assert ai_text.still_there(proj, sid, typed) == []  # the author's sentences are not marked as the AI's
    assert client.get(url, follow_redirects=False).status_code == 303  # accepted: the proposal is over


def test_text_saved_after_the_proposal_was_opened_is_not_overwritten(client, proposal):
    proj, sid, url = proposal
    assert "O seu texto foi mantido" not in client.get(url).text
    typed = BASE.strip() + " Frase da outra aba."
    client.post(f"/p/{proj.slug}/s/{sid}/save", data={"text": typed})
    answer = client.post(f"{url}/accept", data={"text": POLISHED.strip() + " Ajuste meu.", "rev": 0})
    assert answer.headers["HX-Redirect"] == url  # shown again instead of saved
    assert store.load(proj.slug).read_section(sid) == typed
    assert client.post(f"{url}/accept", data={"text": POLISHED, "rev": 0}).headers["HX-Redirect"] == url  # old page
    page = client.get(url).text
    assert "Frase da outra aba." in page and "Primeira frase, polida." in page
    client.post(f"{url}/accept", data={"rev": 1})
    final = store.load(proj.slug).read_section(sid)
    assert "Frase da outra aba." in final and "Primeira frase, polida." in final


def test_proposal_survives_a_section_approved_meanwhile(client, proposal):
    proj, sid, url = proposal
    client.post(f"/p/{proj.slug}/s/{sid}/approve", data={})
    assert client.post(f"{url}/accept", data={"rev": 0}).status_code == 400
    assert store.load(proj.slug).read_section(sid) == BASE.strip()
    assert client.get(url, follow_redirects=False).status_code == 200
