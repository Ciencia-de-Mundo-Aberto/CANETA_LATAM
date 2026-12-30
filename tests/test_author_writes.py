"""The author writes: by default the AI points out and asks; rewriting exists only in assisted mode."""

import pytest
from fastapi.testclient import TestClient

from caneta import config
from caneta import project as store
from caneta.app import create_app
from caneta.llm import registry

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
