"""A refused file or action says why, on the screen."""

import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from caneta import project as store
from caneta.app import create_app


@pytest.fixture
def client():
    return TestClient(create_app(), raise_server_exceptions=False)


def reason(response):
    """What caneta.js shows: only a refusal in plain text carries the reason."""
    assert response.status_code == 400 and response.headers["content-type"].startswith("text/plain"), response.text[:300]
    return response.text


@pytest.mark.parametrize("name, data, why", [
    ("artigo.pages", b"x", "formato não suportado: .pages"),
    ("projeto.zip", b"nada", "não é um zip válido"),
    ("artigo.docx", b"nada", "Não consegui ler este arquivo")])
def test_refused_article_says_why(client, name, data, why):
    assert why in reason(client.post("/projects/import", files={"file": (name, data)}))
    assert store.list_projects() == []


@pytest.mark.parametrize("manifest", [[], {"app": "caneta", "format": "x"}, {"app": "caneta", "format": 1, "files": [1]},
                                      {"app": "outro"}, {"app": "caneta", "format": 1, "title": ["a"], "files": {}}])
def test_damaged_checkpoint_says_why(client, tmp_path, manifest):
    path = tmp_path / "x.caneta"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("caneta-checkpoint.json", json.dumps(manifest))
    assert reason(client.post("/projects/checkpoint", files={"file": ("x.caneta", path.read_bytes())}))


def test_refused_material_says_why(client):
    proj = store.create("Material")
    assert "não é um zip válido" in reason(client.post(f"/p/{proj.slug}/material", files={"files": ("a.zip", b"nada")}))


def test_export_that_fails_has_a_page_with_the_reason_and_a_way_back(client):
    proj = store.create("Exportar")
    r = client.get(f"/p/{proj.slug}/export/titlepage")
    assert r.status_code == 400 and "nenhum autor cadastrado" in r.text and f'href="/p/{proj.slug}/export"' in r.text


def test_missing_section_says_why_to_the_page(client):
    proj = store.create("Seção")
    r = client.post(f"/p/{proj.slug}/s/nada/approve", headers={"HX-Request": "true"})
    assert "nada" in reason(r)
    r = client.post(f"/p/{proj.slug}/s/nada/save", data={"text": "x"})
    assert r.status_code == 409 and r.headers["content-type"].startswith("text/plain")
    r = client.get(f"/p/{proj.slug}/s/nada", headers={"HX-Request": "true"})
    assert r.status_code == 404 and r.headers["content-type"].startswith("text/plain")
